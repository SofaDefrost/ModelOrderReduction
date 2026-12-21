"""
A snake falling on a caduceus: a free object, with contacts.

The meshes of the caduceus and the texture of the snake are in the share directory of SOFA.
"""
import os

from Sofa.Units.Definitions import cm, kg, kPa, m, s
from Sofa.Units.UnitSystem import MechanicalUnitSystem


scene_unit = MechanicalUnitSystem(s, cm, kg)

mesh_directory = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mesh")
snake_translation = [0, 5, 0]


def createScene(rootNode):

    rootNode.gravity = [0, -scene_unit(9.81, m / s**2), 0]
    rootNode.dt = scene_unit(0.02, s)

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
            'Sofa.GL.Component.Rendering3D',
            'Sofa.GL.Component.Shader'
            ])

    rootNode.addObject('VisualStyle', displayFlags="showVisualModels")
    rootNode.addObject('FreeMotionAnimationLoop')
    rootNode.addObject('BlockGaussSeidelConstraintSolver', tolerance=1e-6, maxIterations=500)
    rootNode.addObject('CollisionPipeline')
    rootNode.addObject('BruteForceBroadPhase')
    rootNode.addObject('BVHNarrowPhase')
    rootNode.addObject('CollisionResponse', response="FrictionContactConstraint", responseParams="mu=0.7")
    rootNode.addObject('LocalMinDistance', alarmDistance=scene_unit(2.5, cm), contactDistance=scene_unit(0.1, cm), angleCone=0.05)

    rootNode.addObject('Camera', position=[0, 30, 90], lookAt=[0, 30, 0])
    rootNode.addObject('LightManager')
    rootNode.addObject('SpotLight', name="light1", color=[1, 1, 1], position=[0, 80, 25], direction=[0, -1, -0.8], cutoff=30, exponent=1)
    rootNode.addObject('SpotLight', name="light2", color=[1, 1, 1], position=[0, 40, 100], direction=[0, 0, -1], cutoff=30, exponent=1)

    with rootNode.addChild("Snake") as snake:
        snake.addObject('EulerImplicitIntegrationScheme', rayleighStiffness=0.1, rayleighMass=0.1)
        snake.addObject('SparseLDLSolver', template="CompressedRowSparseMatrixMat3x3")
        snake.addObject('MeshVTKLoader', name="loader", filename=os.path.join(mesh_directory, "snake0.vtu"), rotation=[-90, 0, 0], translation=snake_translation)
        snake.addObject('TetrahedronSetTopologyContainer', name="topology", src="@loader")
        snake.addObject('MechanicalObject', template="Vec3", name="state")
        snake.addObject('UniformMass', totalMass=scene_unit(1, kg))
        snake.addObject('CorotationalFEMForceField', template="Vec3,Tetrahedron", name="FEM", youngModulus=scene_unit(1000, kPa), poissonRatio=0.4, consistentTangent=False)
        snake.addObject('LinearSolverConstraintCorrection')

        with snake.addChild("collision") as collision:
            collision.addObject('MeshOBJLoader', name="loader", filename=os.path.join(mesh_directory, "meca_snake_900tri.obj"), translation=snake_translation)
            collision.addObject('MeshTopology', src="@loader", name="topology")
            collision.addObject('MechanicalObject', name="collision_state")
            collision.addObject('TriangleCollisionModel', selfCollision=False)
            collision.addObject('LineCollisionModel', selfCollision=False)
            collision.addObject('PointCollisionModel', selfCollision=False)
            collision.addObject('BarycentricMapping', input="@../state", output="@collision_state")

        for name, mesh, options in (("body", "snake_body.obj", dict(texturename="textures/snakeColorMap.png", color=[1, 1, 1, 0.6])),
                                    ("cornea", "snake_cornea.obj", {}), ("eye", "snake_yellowEye.obj", {})):
            with snake.addChild(name) as visual:
                visual.addObject('MeshOBJLoader', name="loader", filename=os.path.join(mesh_directory, mesh))
                visual.addObject('OglModel', name="model", src="@loader", translation=snake_translation, **options)
                visual.addObject('BarycentricMapping', input="@../state", output="@model")

    with rootNode.addChild("base") as base:
        for name, mesh, models in (("stick", "mesh/collision_batons.obj", ("Line", "Point")),
                                   ("blobs", "mesh/collision_boules_V3.obj", ("Triangle", "Line", "Point")),
                                   ("foot", "mesh/collision_pied.obj", ("Triangle", "Line", "Point"))):
            with base.addChild(name) as obstacle:
                obstacle.addObject('MeshOBJLoader', name="loader", filename=mesh)
                obstacle.addObject('MeshTopology', src="@loader", name="topology")
                obstacle.addObject('MechanicalObject', name="collision_state")
                for model in models:
                    obstacle.addObject(model + 'CollisionModel', simulated=False, moving=False)
        with base.addChild("visual") as visual:
            visual.addObject('MeshOBJLoader', name="loader", filename="mesh/SOFA_pod.obj", handleSeams=True)
            visual.addObject('OglModel', name="model", src="@loader", color=[1, 69 / 255, 0])

    return rootNode


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("Caduceus", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
