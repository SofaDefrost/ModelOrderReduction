"""
The robot Sofia walking: a rigid body and six soft legs, those of ../SofiaLeg.py.

Each leg is simulated in its own frame, attached to the body. A mapping combines the deformation of the leg and the
motion of the body, to compute the contacts with the floor. As a consequence:
 - the legs are the same object, whatever their position and the motion of the body: a single reduced model is enough,
 - the legs and the body only interact through the contacts. The gravity applied on the legs does not turn with the
   body, which must remain almost horizontal.

The robot walks forward. In the GUI, the arrow keys (with Ctrl) change the direction: up, down, left, right.
"""
import os
import sys

import numpy as np
from Sofa.Units.Definitions import kg, m, mm, s

import Sofa

directory = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(directory, ".."))
import SofiaLeg
from SofiaLeg import oriented_box, scene_unit

# Center of the body, which is 30 mm high
body_center = np.array(scene_unit([0 * mm, 15 * mm, 0 * mm]))

# Position of the frames of the legs in the world, before the robot moves
leg_positions = np.array([scene_unit([x * mm, 0 * mm, z * mm])
                          for x, z in ((-90, 90), (-90, -90), (90, 90), (90, -90), (0, -105), (0, 105))])

# Three legs start walking after the three others, so that there are always three legs on the floor
leg_delays = scene_unit([0.8 * s, 0 * s, 0.8 * s, 0 * s, 0.8 * s, 0 * s])

# Duration of one turn of the actuators
period = scene_unit(2.5, s)

contact_distance = scene_unit(1.5, mm)
# Just below the feet
floor_height = scene_unit(-42, mm)

# Directions of the legs on the sides z > 0 and z < 0, for each arrow key
directions = {
    chr(19): (1, 1),  # up: forward
    chr(21): (-1, -1),  # down: backward
    chr(18): (-1, 1),  # left
    chr(20): (1, -1),  # right
}


class WalkController(Sofa.Core.Controller):
    """Each actuator follows a circle. It starts at the lowest point, which is its rest position"""

    def __init__(self, *args, actuators, **kwargs):
        Sofa.Core.Controller.__init__(self, *args, **kwargs)
        self.actuators = actuators
        self.angles = np.zeros(len(actuators))
        self.sides = directions[chr(19)]

    def onAnimateBeginEvent(self, event):
        root = self.getContext().getRoot()
        time = root.time.value + root.dt.value
        for i, actuator in enumerate(self.actuators):
            if time > leg_delays[i]:
                side = self.sides[0] if leg_positions[i][2] > 0 else self.sides[1]
                self.angles[i] += side * 2 * np.pi * root.dt.value / period
            offset = SofiaLeg.actuator_radius * np.array([np.sin(self.angles[i]), 1 - np.cos(self.angles[i]), 0])
            actuator.position.value = actuator.rest_position.value + offset

    def onKeypressedEvent(self, event):
        self.sides = directions.get(event["key"], self.sides)


def add_floor(rootNode):
    size, y = scene_unit(1000, mm), floor_height
    with rootNode.addChild("floor") as floor:
        floor.addObject('TriangleSetTopologyContainer', name="topology", position=[[-size, y, -size], [-size, y, size], [size, y, size], [size, y, -size]],
                        triangles=[[0, 1, 2], [0, 2, 3]])
        floor.addObject('MechanicalObject', template="Vec3", name="state")
        floor.addObject('TriangleCollisionModel', simulated=False, moving=False, group=0)
        with floor.addChild("visual") as visual:
            visual.addObject('OglModel', name="model", src="@../topology", color=[0.6, 0.6, 0.6, 1])


def add_body(parent):
    """:return: The node containing the frames of the legs"""
    # Inertia divided by the mass: the one of a box with the dimensions of the body
    x, y, z = scene_unit([250 * mm, 30 * mm, 175 * mm])
    inertia = np.diag([y**2 + z**2, x**2 + z**2, x**2 + y**2]) / 12
    vertex_mass = [scene_unit(0.5, kg), x * y * z, *inertia.ravel()]

    with parent.addChild("body") as body:
        body.addObject('EulerImplicitIntegrationScheme')
        body.addObject('SparseLDLSolver', template="CompressedRowSparseMatrixd")
        body.addObject('MechanicalObject', template="Rigid3", name="state", position=[*body_center, 0, 0, 0, 1])
        body.addObject('UniformMass', vertexMass=" ".join(map(str, vertex_mass)))
        body.addObject('LinearSolverConstraintCorrection')

        with body.addChild("visual") as visual:
            visual.addObject('MeshOBJLoader', name="loader", filename=os.path.join(directory, "mesh", "body_surf.obj"))
            visual.addObject('OglModel', name="model", src="@loader", color=[0.1, 0.4, 0.9, 1])
            visual.addObject('RigidMapping', input="@../state", output="@model", globalToLocalCoords=True)

        with body.addChild("frames") as frames:
            frames.addObject('MechanicalObject', template="Rigid3", name="state",
                             position=[[*(position - body_center), 0, 0, 0, 1] for position in leg_positions])
            frames.addObject('RigidMapping', input="@../state", output="@state")

    return frames


def add_walking_leg(parent, name):
    """:return: The node of the leg, and the MechanicalObject of the actuator"""
    leg, actuator = SofiaLeg.add_leg(parent, name, with_visual=False)
    leg.addObject('LinearSolverConstraintCorrection')

    # Only the bottom of the leg touches the floor
    leg.addObject('BoxROI', name="foot", orientedBox=[*oriented_box([[-25, -42, -7], [25, -42, -7], [25, -39, -7]], 2),
                                                      *oriented_box([[-25, -42, 7], [25, -42, 7], [25, -39, 7]], 2)])
    return leg, actuator


def add_leg_in_world(parent, name, leg, frames, index):
    """
    The leg in the world depends on both the leg and the body. As they have their own solver, its node must not be under
    one of them, but after both: the mapping is then updated by the animation loop
    """
    with parent.addChild(name) as world:
        world.addObject('TetrahedronSetTopologyContainer', name="topology", position=leg.loader.position.linkpath,
                        tetrahedra=leg.loader.tetrahedra.linkpath)
        state = world.addObject('MechanicalObject', template="Vec3", name="state")
        world.addObject('DeformableOnRigidFrameMapping', input1=leg.state.getLinkPath(), input2=frames.state.getLinkPath(),
                        output=state.getLinkPath(), index=index)

        with world.addChild("collision") as collision:
            collision.addObject('MechanicalObject', template="Vec3", name="collision_state")
            collision.addObject('PointCollisionModel', group=1)
            collision.addObject('SubsetMapping', input="@../state", output="@collision_state", indices=leg.foot.indices.linkpath)

        with world.addChild("visual") as visual:
            visual.addObject('MeshSTLLoader', name="loader", filename=os.path.join(SofiaLeg.mesh_directory, "sofia_leg.stl"),
                             translation=leg_positions[index])
            visual.addObject('OglModel', name="model", src="@loader", color=[0.9, 0.9, 0.85, 1])
            visual.addObject('BarycentricMapping', input="@../state", output="@model")


def createScene(rootNode):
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
            'Sofa.Component.IO.Mesh',
            'Sofa.Component.IntegrationScheme.Backward',
            'Sofa.Component.LinearSolver.Direct',
            'Sofa.Component.Mapping.Linear',
            'Sofa.Component.Mapping.NonLinear',
            'Sofa.Component.Mass',
            'Sofa.Component.SolidMechanics.FEM.Elastic',
            'Sofa.Component.SolidMechanics.Spring',
            'Sofa.Component.StateContainer',
            'Sofa.Component.Topology.Container.Dynamic',
            'Sofa.Component.Visual',
            'Sofa.GL.Component.Rendering3D'
            ])

    rootNode.addObject('VisualStyle', displayFlags="showVisualModels")
    rootNode.addObject('FreeMotionAnimationLoop')
    rootNode.addObject('BlockGaussSeidelConstraintSolver', name="constraint_solver", maxIterations=1000, tolerance=1e-6)
    rootNode.addObject('CollisionPipeline')
    rootNode.addObject('BruteForceBroadPhase')
    rootNode.addObject('BVHNarrowPhase')
    rootNode.addObject('CollisionResponse', response="FrictionContactConstraint", responseParams="mu=1")
    rootNode.addObject('LocalMinDistance', alarmDistance=scene_unit(10, mm), contactDistance=contact_distance)
    # The default clipping planes are too close for a scene in millimeters
    rootNode.addObject('Camera', position=scene_unit([300 * mm, 250 * mm, 450 * mm]), lookAt=scene_unit([0 * mm, 0 * mm, 0 * mm]),
                       zNear=scene_unit(1, mm), zFar=scene_unit(5000, mm))

    add_floor(rootNode)
    with rootNode.addChild("sofia") as sofia:
        frames = add_body(sofia)
        legs = [add_walking_leg(sofia, f"leg{index}") for index in range(len(leg_positions))]
        for index, (leg, _) in enumerate(legs):
            add_leg_in_world(sofia, f"leg{index}_world", leg, frames, index)
    rootNode.addObject(WalkController(name="walk_controller", actuators=[actuator for _, actuator in legs]))

    return rootNode


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("Sofia", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
