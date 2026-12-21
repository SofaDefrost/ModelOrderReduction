"""A soft sphere sliding and rolling on an inclined plane, with friction: a free object, whose fine surface has many contacts"""
import os

from Sofa.Units.Definitions import kg, kPa, m, mm, s
from Sofa.Units.UnitSystem import MechanicalUnitSystem

scene_unit = MechanicalUnitSystem(s, mm, kg)

mesh_directory = os.path.dirname(os.path.abspath(__file__))
sphere_translation = scene_unit([0 * mm, 7 * mm, 0 * mm])
plane_rotation = [20, 0, 0]
plane_scale = 5  # the original one is a square of 40 mm
# The sphere rolls without sliding if the friction is large enough, and never rolls without friction
default_friction = 0.6


def createScene(rootNode, friction=default_friction):

    rootNode.gravity = [0, -scene_unit(9.81, m / s**2), 0]
    rootNode.dt = scene_unit(5e-3, s)

    with rootNode.addChild("plugins") as plugins:
        plugins.addObject('RequiredPlugin', pluginName=[
            'Sofa.Component.AnimationLoop',
            'Sofa.Component.Collision.Detection.Algorithm',
            'Sofa.Component.Collision.Detection.Intersection',
            'Sofa.Component.Collision.Geometry',
            'Sofa.Component.Collision.Response.Contact',
            'Sofa.Component.Constraint.Lagrangian.Correction',
            'Sofa.Component.Constraint.Lagrangian.Solver',
            'Sofa.Component.IO.Mesh',
            'Sofa.Component.IntegrationScheme.Backward',
            'Sofa.Component.LinearSolver.Direct',
            'Sofa.Component.Mapping.Linear',
            'Sofa.Component.Mass',
            'Sofa.Component.SolidMechanics.FEM.Elastic',
            'Sofa.Component.StateContainer',
            'Sofa.Component.Topology.Container.Constant',
            'Sofa.Component.Topology.Container.Dynamic',
            'Sofa.Component.Visual',
            'Sofa.GL.Component.Rendering3D'
            ])

    # The collision points would hide the visual model of the sphere
    rootNode.addObject('VisualStyle', displayFlags="showVisualModels hideCollisionModels")
    rootNode.addObject('FreeMotionAnimationLoop')
    rootNode.addObject('BlockGaussSeidelConstraintSolver', name="constraint_solver", maxIterations=1000, tolerance=1e-6)
    rootNode.addObject('CollisionPipeline')
    rootNode.addObject('BruteForceBroadPhase')
    rootNode.addObject('BVHNarrowPhase')
    rootNode.addObject('CollisionResponse', response="FrictionContactConstraint", responseParams=f"mu={friction}")
    rootNode.addObject('LocalMinDistance', alarmDistance=scene_unit(1, mm), contactDistance=scene_unit(0.5, mm), angleCone=0.01)

    with rootNode.addChild("sphere") as sphere:
        sphere.addObject('EulerImplicitIntegrationScheme', rayleighStiffness=0.1, rayleighMass=0.1)
        sphere.addObject('SparseLDLSolver', template="CompressedRowSparseMatrixMat3x3")
        sphere.addObject('MeshVTKLoader', name="loader", filename=os.path.join(mesh_directory, "sphere.vtk"), translation=sphere_translation)
        sphere.addObject('MeshTopology', name="topology", src="@loader")
        sphere.addObject('MechanicalObject', template="Vec3", name="state")
        sphere.addObject('UniformMass', totalMass=scene_unit(0.1, kg))
        sphere.addObject('CorotationalFEMForceField', template="Vec3,Tetrahedron", name="fem", youngModulus=scene_unit(30, kPa), poissonRatio=0.45, consistentTangent=False)
        sphere.addObject('LinearSolverConstraintCorrection')

        with sphere.addChild("collision") as collision:
            collision.addObject('MeshSTLLoader', name="loader", filename=os.path.join(mesh_directory, "sphereFine.stl"), translation=sphere_translation)
            collision.addObject('TriangleSetTopologyContainer', name="topology", src="@loader")
            collision.addObject('MechanicalObject', template="Vec3", name="collision_state")
            # Only the points: the reduction of the contacts finds one force per point
            collision.addObject('PointCollisionModel', name="points", group=0)
            collision.addObject('BarycentricMapping', input="@../state", output="@collision_state")

        # A checkerboard of two materials, to see the rotation. They are lost if the file is read by a MeshOBJLoader
        with sphere.addChild("visual") as visual:
            visual.addObject('OglModel', name="model", filename=os.path.join(mesh_directory, "sphere_visual.obj"), translation=sphere_translation)
            visual.addObject('BarycentricMapping', input="@../state", output="@model")

    with rootNode.addChild("plane") as plane:
        # in the share directory of SOFA
        plane.addObject('MeshOBJLoader', name="loader", filename="mesh/floorFlat.obj", triangulate=True, rotation=plane_rotation, scale3d=[plane_scale, 1, plane_scale])
        plane.addObject('MeshTopology', src="@loader")
        plane.addObject('MechanicalObject', src="@loader")
        plane.addObject('TriangleCollisionModel', simulated=False, moving=False, group=1)
        # In its own node: an OglModel is a state, and a node has only one state
        with plane.addChild("visual") as visual:
            visual.addObject('OglModel', name="model", src="@../loader", color=[1, 0, 0, 1])

    return rootNode


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("SphereOnAPlane", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
