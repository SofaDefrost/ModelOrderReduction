"""
Two soft fingers gripping a deformable ball: they hang face to face, and each one is actuated by a cable.

The ball lies on a platform. Once the fingers hold it, the platform goes down: the fingers carry the ball.
Without the ball, the fingers pinch each other.

The fingers are the one of finger/Finger.py. It requires the plugin SoftRobots.
"""
import os
import sys

import numpy as np
from Sofa.Units.Definitions import kg, kPa, m, mm, s

import Sofa

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "finger"))
from Finger import cable_path, mesh_directory, scene_unit

ball_mesh_directory = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "bouncingBall")

# Distance between the backs of the two fingers at their base. Each one is 15 mm thick
opening = scene_unit(58, mm)

# Angle of the fingers at rest, in degrees: the tips are further apart than the bases
tilt = 5

# Width of a finger, along z
width = scene_unit(15, mm)

ball_radius = scene_unit(13, mm)
# In front of the notch between the last two pads of each finger: the ball is held by the pads on both sides of it.
# The pads are convex, so an object in front of a single one would slip
ball_center = np.array(scene_unit([0 * mm, -62 * mm, 0 * mm]))
contact_distance = scene_unit(0.5, mm)


def cable_displacements(time):
    """
    Displacements of the cables of the left and right fingers. They close during 1 s. After 2 s, one cable is
    pulled while the other one is released, alternately: the fingers move the ball from side to side
    """
    time = time / scene_unit(1, s)
    closed = scene_unit(16, mm) * np.sin(np.pi / 2 * min(time, 1))**2
    difference = scene_unit(2, mm) * np.sin(np.pi * max(time - 2, 0))
    return closed + difference, closed - difference


def platform_height(time):
    """The platform touches the ball, then goes down by 70 mm between 1.2 s and 2 s"""
    progress = np.clip((time / scene_unit(1, s) - 1.2) / 0.8, 0, 1)
    top = ball_center[1] - ball_radius - contact_distance
    return top - scene_unit(70, mm) * np.sin(np.pi / 2 * progress)**2


class PlatformController(Sofa.Core.Controller):
    def __init__(self, *args, state, **kwargs):
        Sofa.Core.Controller.__init__(self, *args, **kwargs)
        self.state = state

    def onAnimateBeginEvent(self, event):
        positions = np.array(self.state.rest_position.value)
        positions[:, 1] = platform_height(self.getContext().getTime())
        # The contacts are detected on the free position. No integration scheme computes it for the platform
        self.state.position.value = positions
        self.state.free_position.value = positions


class CableController(Sofa.Core.Controller):
    def __init__(self, *args, cables, displacements, **kwargs):
        Sofa.Core.Controller.__init__(self, *args, **kwargs)
        self.cables = cables
        self.displacements = displacements

    def onAnimateBeginEvent(self, event):
        for cable, displacement in zip(self.cables, self.displacements(self.getContext().getTime())):
            cable.value.value = [float(displacement)]


def add_finger(rootNode, name, rotation, translation, color, group):
    """
    :param rotation: Euler angles in degrees, around x, then y, then z
    :return: The cable
    """
    placement = dict(rotation=rotation, translation=translation)

    def place(points):
        x, y, z = np.radians(rotation)
        rotation_x = np.array([[1, 0, 0], [0, np.cos(x), -np.sin(x)], [0, np.sin(x), np.cos(x)]])
        rotation_y = np.array([[np.cos(y), 0, np.sin(y)], [0, 1, 0], [-np.sin(y), 0, np.cos(y)]])
        rotation_z = np.array([[np.cos(z), -np.sin(z), 0], [np.sin(z), np.cos(z), 0], [0, 0, 1]])
        return np.asarray(points) @ (rotation_z @ rotation_y @ rotation_x).T + translation

    # Oriented box: three corners of its middle plane, and its thickness
    margin = 0.1
    clamped = place(scene_unit([[-15 * mm, 0 * mm, 7.5 * mm], [5 * mm, 0 * mm, 7.5 * mm], [5 * mm, 10 * mm, 7.5 * mm]])
                    + scene_unit(margin, mm) * np.array([[-1, -1, 0], [1, -1, 0], [1, 1, 0]]))

    with rootNode.addChild(name) as finger:
        # Each finger has its own integration scheme and linear solver: this is required to reduce it
        finger.addObject('EulerImplicitIntegrationScheme')
        finger.addObject('SparseLDLSolver', template="CompressedRowSparseMatrixMat3x3")
        finger.addObject('MeshVTKLoader', name="loader", filename=os.path.join(mesh_directory, "finger.vtk"), **placement)
        finger.addObject('TetrahedronSetTopologyContainer', name="topology", position="@loader.position", tetrahedra="@loader.tetrahedra")
        finger.addObject('MechanicalObject', template="Vec3", name="state")
        finger.addObject('UniformMass', totalMass=scene_unit(0.05, kg))
        finger.addObject('CorotationalFEMForceField', template="Vec3,Tetrahedron", name="fem", youngModulus=scene_unit(600, kPa), poissonRatio=0.45, consistentTangent=False)

        finger.addObject('BoxROI', name="box", orientedBox=[*clamped.ravel(), width + scene_unit(2 * margin, mm)])
        finger.addObject('FixedProjectiveConstraint', indices="@box.indices")

        with finger.addChild("cable") as cable_node:
            cable_node.addObject('MechanicalObject', template="Vec3", name="cable_state", position=place(cable_path))
            cable = cable_node.addObject('CableConstraint', name="cable", indices=list(range(len(cable_path))),
                                         valueType="displacement", value=0,
                                         pullPoint=place(scene_unit([0 * mm, 12.5 * mm, 2.5 * mm])))
            cable_node.addObject('BarycentricMapping', input="@../state", output="@cable_state")

        with finger.addChild("collision") as collision:
            collision.addObject('MeshSTLLoader', name="loader", filename=os.path.join(mesh_directory, "finger.stl"), **placement)
            collision.addObject('TriangleSetTopologyContainer', name="topology", position="@loader.position", triangles="@loader.triangles")
            collision.addObject('MechanicalObject', template="Vec3", name="collision_state")
            collision.addObject('TriangleCollisionModel', group=group)
            collision.addObject('LineCollisionModel', group=group)
            collision.addObject('PointCollisionModel', group=group)
            collision.addObject('BarycentricMapping', input="@../state", output="@collision_state")

        finger.addObject('LinearSolverConstraintCorrection')

        with finger.addChild("visual") as visual:
            visual.addObject('MeshSTLLoader', name="loader", filename=os.path.join(mesh_directory, "finger.stl"), **placement)
            visual.addObject('OglModel', name="model", src="@loader", color=color)
            visual.addObject('BarycentricMapping', input="@../state", output="@model")

    return cable


def add_ball(rootNode, group):
    """The ball is not reduced: contrary to the fingers, it is free to turn"""
    # The diameter of the mesh is 10
    placement = dict(scale=ball_radius / 5, translation=ball_center)
    with rootNode.addChild("ball") as ball:
        ball.addObject('EulerImplicitIntegrationScheme', rayleighStiffness=0.01)
        ball.addObject('SparseLDLSolver', template="CompressedRowSparseMatrixMat3x3")
        ball.addObject('MeshVTKLoader', name="loader", filename=os.path.join(ball_mesh_directory, "sphere.vtk"), **placement)
        ball.addObject('TetrahedronSetTopologyContainer', name="topology", position="@loader.position", tetrahedra="@loader.tetrahedra")
        ball.addObject('MechanicalObject', template="Vec3", name="state")
        ball.addObject('UniformMass', totalMass=scene_unit(1000, kg / m**3) * 4 / 3 * np.pi * ball_radius**3)
        ball.addObject('CorotationalFEMForceField', template="Vec3,Tetrahedron", name="fem", youngModulus=scene_unit(20, kPa), poissonRatio=0.4, consistentTangent=False)
        ball.addObject('LinearSolverConstraintCorrection')

        with ball.addChild("collision") as collision:
            collision.addObject('MeshSTLLoader', name="loader", filename=os.path.join(ball_mesh_directory, "sphere.stl"), **placement)
            collision.addObject('TriangleSetTopologyContainer', name="topology", position="@loader.position", triangles="@loader.triangles")
            collision.addObject('MechanicalObject', template="Vec3", name="collision_state")
            collision.addObject('TriangleCollisionModel', group=group)
            collision.addObject('LineCollisionModel', group=group)
            collision.addObject('PointCollisionModel', group=group)
            collision.addObject('BarycentricMapping', input="@../state", output="@collision_state")

        with ball.addChild("visual") as visual:
            visual.addObject('OglModel', name="model", src="@../collision/loader", color=[0.3, 0.8, 0.3, 1])
            visual.addObject('BarycentricMapping', input="@../state", output="@model")


def add_platform(rootNode, group):
    """Narrower than the ball: the fingers do not touch it"""
    x, z, y = scene_unit(9, mm), scene_unit(9, mm), platform_height(0)
    with rootNode.addChild("platform") as platform:
        platform.addObject('TriangleSetTopologyContainer', name="topology", position=[[-x, y, -z], [-x, y, z], [x, y, z], [x, y, -z]],
                           triangles=[[0, 1, 2], [0, 2, 3]])
        state = platform.addObject('MechanicalObject', template="Vec3", name="state")
        platform.addObject('TriangleCollisionModel', simulated=False, group=group)
        platform.addObject('LineCollisionModel', simulated=False, group=group)
        platform.addObject('PointCollisionModel', simulated=False, group=group)
        platform.addObject(PlatformController(name="platform_controller", state=state))
        with platform.addChild("visual") as visual:
            visual.addObject('OglModel', name="model", src="@../topology", color=[0.6, 0.6, 0.6, 1])
            visual.addObject('IdentityMapping', input="@../state", output="@model")


def createScene(rootNode, displacements=cable_displacements, with_ball=True):
    """
    :param displacements: Function giving the displacements of the two cables at a given time
    :param with_ball: Without the ball and the platform, the fingers pinch each other
    """
    rootNode.gravity = [0, -scene_unit(9.81, m / s**2), 0]
    rootNode.dt = scene_unit(0.01, s)

    with rootNode.addChild("plugins") as plugins:
        plugins.addObject('RequiredPlugin', pluginName=[
            'SoftRobots',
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
            'Sofa.Component.Mass',
            'Sofa.Component.SolidMechanics.FEM.Elastic',
            'Sofa.Component.StateContainer',
            'Sofa.Component.Topology.Container.Dynamic',
            'Sofa.Component.Visual',
            'Sofa.GL.Component.Rendering3D'
            ])

    rootNode.addObject('VisualStyle', displayFlags="showVisualModels showInteractionForceFields")
    rootNode.addObject('FreeMotionAnimationLoop')
    rootNode.addObject('BlockGaussSeidelConstraintSolver', name="constraint_solver", maxIterations=1000, tolerance=1e-6)
    rootNode.addObject('CollisionPipeline')
    rootNode.addObject('BruteForceBroadPhase')
    rootNode.addObject('BVHNarrowPhase')
    rootNode.addObject('CollisionResponse', response="FrictionContactConstraint", responseParams="mu=0.8")
    rootNode.addObject('LocalMinDistance', alarmDistance=scene_unit(1.5, mm), contactDistance=contact_distance, angleCone=0.01)
    # The default clipping planes are too close for a scene in millimeters
    rootNode.addObject('Camera', position=scene_unit([60 * mm, -30 * mm, 220 * mm]), lookAt=scene_unit([0 * mm, -50 * mm, 0 * mm]),
                       zNear=scene_unit(1, mm), zFar=scene_unit(1000, mm))

    # The finger of finger/Finger.py is along -x, and bends towards +y. Here, both hang along -y, tilted outwards, and bend towards each other
    left = add_finger(rootNode, "left", [0, 180, -90 - tilt], [-opening / 2, 0, width / 2], [0.9, 0.4, 0.1, 1], group=0)
    right = add_finger(rootNode, "right", [0, 0, 90 + tilt], [opening / 2, 0, -width / 2], [0.1, 0.4, 0.9, 1], group=1)
    if with_ball:
        add_ball(rootNode, group=2)
        add_platform(rootNode, group=3)
    rootNode.addObject(CableController(name="cable_controller", cables=[left, right], displacements=displacements))

    return rootNode


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("PinchingFingers", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
