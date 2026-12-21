"""
Two soft beams in contact: each one is clamped at one end, and a load presses the tip of the upper beam on the lower one.

The beams are perpendicular. The lateral part of the load makes the upper beam slide along the lower one, with friction.
"""
import numpy as np
from Sofa.Units.Definitions import N, kg, kPa, m, mm, s
from Sofa.Units.UnitSystem import MechanicalUnitSystem

import Sofa

scene_unit = MechanicalUnitSystem(s, mm, kg)

length, width = scene_unit(100, mm), scene_unit(12, mm)
young_modulus, poisson_ratio, density = scene_unit(1000, kPa), 0.4, scene_unit(1000, kg / m**3)

# Number of nodes along the length, and in each direction of the cross-section
nb_nodes_length, nb_nodes_width = 33, 5

# Distance between the beams at rest
gap = scene_unit(4, mm)

# The beams cross at this distance from their clamped ends
crossing = 0.75 * length

vertical_load, lateral_load = scene_unit(0.4, N), scene_unit(0.12, N)


def tip_load(time):
    """Two successive presses on the lower beam. During each one, the upper beam slides on one side, then on the other"""
    phase = np.pi * time / scene_unit(1, s)
    return [0, -vertical_load * np.sin(phase)**2, lateral_load * np.sin(2 * phase)]


class TipLoad(Sofa.Core.Controller):
    def __init__(self, *args, force_field, load, **kwargs):
        Sofa.Core.Controller.__init__(self, *args, **kwargs)
        self.force_field = force_field
        self.load = load

    def onAnimateBeginEvent(self, event):
        self.force_field.totalForce.value = self.load(self.getContext().getTime())


def box_surface(corner_min, corner_max, n):
    """Quads on the surface of a box, oriented outwards, with n[i] nodes along the axis i"""
    positions, quads = [], []
    for axis in range(3):
        u, v = (axis + 1) % 3, (axis + 2) % 3
        for side in (0, 1):
            first = len(positions)
            for j in range(n[v]):
                for i in range(n[u]):
                    ratio = np.zeros(3)
                    ratio[[axis, u, v]] = side, i / (n[u] - 1), j / (n[v] - 1)
                    positions.append(corner_min + ratio * (np.asarray(corner_max) - corner_min))
            for j in range(n[v] - 1):
                for i in range(n[u] - 1):
                    a = first + i + j * n[u]
                    quad = [a, a + 1, a + 1 + n[u], a + n[u]]
                    quads.append(quad if side else quad[::-1])
    # The nodes on the edges of the box are shared by several faces
    positions, indices = np.unique(np.round(positions, 9), axis=0, return_inverse=True)
    return positions, indices.ravel()[np.array(quads)]


def add_beam(rootNode, name, axis, corner_min, color, group):
    """
    :param axis: Direction of the beam: 0 for x, 2 for z. The beam is clamped at its end of smallest coordinate
    """
    size, n = np.full(3, width), np.full(3, nb_nodes_width)
    size[axis], n[axis] = length, nb_nodes_length
    corner_min = np.asarray(corner_min, dtype=float)
    corner_max = corner_min + size
    margin = width / 100

    def end_box(coordinate):
        box_min, box_max = corner_min - margin, corner_max + margin
        box_min[axis], box_max[axis] = coordinate - margin, coordinate + margin
        return [*box_min, *box_max]

    with rootNode.addChild(name) as beam:
        # Each beam has its own integration scheme and linear solver: this is required to reduce it
        beam.addObject('EulerImplicitIntegrationScheme', rayleighStiffness=0.02, rayleighMass=0.1)
        beam.addObject('SparseLDLSolver', template="CompressedRowSparseMatrixMat3x3")
        beam.addObject('RegularGridTopology', name="grid", n=n.tolist(), min=corner_min.tolist(), max=corner_max.tolist())
        beam.addObject('MechanicalObject', template="Vec3", name="state")
        beam.addObject('UniformMass', totalMass=density * length * width**2)
        beam.addObject('CorotationalFEMForceField', template="Vec3,Hexahedron", name="fem", youngModulus=young_modulus,
                       poissonRatio=poisson_ratio)

        beam.addObject('BoxROI', name="clamped", box=end_box(corner_min[axis]))
        beam.addObject('FixedProjectiveConstraint', indices="@clamped.indices")
        beam.addObject('BoxROI', name="tip", box=end_box(corner_max[axis]))
        beam.addObject('LinearSolverConstraintCorrection')

        positions, quads = box_surface(corner_min, corner_max, n)
        with beam.addChild("collision") as collision:
            triangles = np.concatenate([quads[:, [0, 1, 2]], quads[:, [0, 2, 3]]])
            collision.addObject('TriangleSetTopologyContainer', name="topology", position=positions, triangles=triangles.tolist())
            collision.addObject('MechanicalObject', template="Vec3", name="collision_state")
            collision.addObject('TriangleCollisionModel', group=group)
            collision.addObject('LineCollisionModel', group=group)
            collision.addObject('PointCollisionModel', group=group)
            collision.addObject('BarycentricMapping', input="@../state", output="@collision_state")

        with beam.addChild("visual") as visual:
            visual.addObject('OglModel', name="model", position=positions, quads=quads.tolist(), color=color)
            visual.addObject('BarycentricMapping', input="@../state", output="@model")

    return beam


def createScene(rootNode, load=tip_load):
    """
    :param load: Function giving the force on the tip of the upper beam at a given time
    """
    rootNode.gravity = [0, -scene_unit(9.81, m / s**2), 0]
    rootNode.dt = scene_unit(0.01, s)

    with rootNode.addChild("plugins") as plugins:
        plugins.addObject('RequiredPlugin', pluginName=[
            'Sofa.Component.AnimationLoop',
            'Sofa.Component.Collision.Detection.Algorithm',
            'Sofa.Component.Collision.Detection.Intersection',
            'Sofa.Component.Collision.Geometry',
            'Sofa.Component.Collision.Response.Contact',
            'Sofa.Component.Constraint.Lagrangian.Correction',
            'Sofa.Component.Constraint.Lagrangian.Solver',
            'Sofa.Component.Constraint.Projective',
            'Sofa.Component.Engine.Select',
            'Sofa.Component.IntegrationScheme.Backward',
            'Sofa.Component.LinearSolver.Direct',
            'Sofa.Component.Mapping.Linear',
            'Sofa.Component.Mass',
            'Sofa.Component.MechanicalLoad',
            'Sofa.Component.SolidMechanics.FEM.Elastic',
            'Sofa.Component.StateContainer',
            'Sofa.Component.Topology.Container.Dynamic',
            'Sofa.Component.Topology.Container.Grid',
            'Sofa.Component.Visual',
            'Sofa.GL.Component.Rendering3D'
            ])

    rootNode.addObject('VisualStyle', displayFlags="showVisualModels")
    rootNode.addObject('FreeMotionAnimationLoop')
    rootNode.addObject('BlockGaussSeidelConstraintSolver', name="constraint_solver", maxIterations=1000, tolerance=1e-6)
    rootNode.addObject('CollisionPipeline')
    rootNode.addObject('BruteForceBroadPhase')
    rootNode.addObject('BVHNarrowPhase')
    rootNode.addObject('CollisionResponse', response="FrictionContactConstraint", responseParams="mu=0.3")
    rootNode.addObject('LocalMinDistance', alarmDistance=scene_unit(3, mm), contactDistance=scene_unit(0.5, mm), angleCone=0.05)
    # The default clipping planes are too close for a scene in millimeters
    # rootNode.addObject('Camera', position=scene_unit([190 * mm, 70 * mm, 125 * mm]), lookAt=scene_unit([50 * mm, -15 * mm, -25 * mm]),
    #                    zNear=scene_unit(1, mm), zFar=scene_unit(1000, mm))

    # The upper beam is along x, centered on z=0. The lower one is along z, centered on x=crossing
    upper = add_beam(rootNode, "upper", 0, [0, 0, -width / 2], [0.9, 0.4, 0.1, 1], group=0)
    add_beam(rootNode, "lower", 2, [crossing - width / 2, -gap - width, -crossing], [0.1, 0.4, 0.9, 1], group=1)

    tip_force = upper.addObject('ConstantForceField', name="tip_load", indices="@tip.indices", totalForce=[0, 0, 0])
    upper.addObject(TipLoad(name="tip_load_controller", force_field=tip_force, load=load))

    return rootNode


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("CrossedBeams", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
