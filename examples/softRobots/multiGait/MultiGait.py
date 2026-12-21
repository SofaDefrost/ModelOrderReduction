"""
A quadruped robot actuated by five cavities, standing on a plane: a free object, with contacts.

It requires the plugin SoftRobots.
"""
import os

from Sofa.Units.Definitions import kg, kPa, m, mm, s
from Sofa.Units.UnitSystem import MechanicalUnitSystem

scene_unit = MechanicalUnitSystem(s, mm, kg)

mesh_directory = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mesh")
cavities = {"centerCavity": "quadriped_Center-cavityREMESHEDlighter.stl",
            "rearLeftCavity": "quadriped_Rear-Left-cavity_collis.stl",
            "rearRightCavity": "quadriped_Rear-Right-cavity_collis.stl",
            "frontLeftCavity": "quadriped_Front-Left-cavity_collis.stl",
            "frontRightCavity": "quadriped_Front-Right-cavity_collis.stl"}


def createScene(rootNode):

    rootNode.gravity = [0, 0, -scene_unit(9.81, m / s**2)]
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
            'Sofa.Component.Engine.Select',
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

    rootNode.addObject('VisualStyle', displayFlags="showVisualModels showBehaviorModels")
    rootNode.addObject('FreeMotionAnimationLoop')
    # NNCG converges faster than Gauss-Seidel with many frictional contacts: at rest on the floor, it reaches
    # in 1000 iterations a smaller residual than Gauss-Seidel in 5000. The tolerance is not reached in general
    rootNode.addObject('NNCGConstraintSolver', tolerance=1e-8, maxIterations=1000)
    rootNode.addObject('CollisionPipeline')
    rootNode.addObject('BruteForceBroadPhase')
    rootNode.addObject('BVHNarrowPhase')
    rootNode.addObject('CollisionResponse', response="FrictionContactConstraint", responseParams="mu=0.7")
    rootNode.addObject('LocalMinDistance', alarmDistance=scene_unit(2.5, mm), contactDistance=scene_unit(0.5, mm), angleCone=0.01)

    with rootNode.addChild("model") as model:
        model.addObject('EulerImplicitIntegrationScheme', rayleighStiffness=0.1, rayleighMass=0.1)
        model.addObject('SparseLDLSolver', template="CompressedRowSparseMatrixMat3x3")
        model.addObject('MeshVTKLoader', name="loader", filename=os.path.join(mesh_directory, "full_quadriped_SMALL.vtk"))
        model.addObject('TetrahedronSetTopologyContainer', name="topology", position="@loader.position", tetrahedra="@loader.tetrahedra")
        model.addObject('MechanicalObject', template="Vec3", name="state")
        model.addObject('UniformMass', totalMass=scene_unit(0.035, kg))
        model.addObject('CorotationalFEMForceField', template="Vec3,Tetrahedron", name="FEM", youngModulus=scene_unit(70, kPa), poissonRatio=0.05, consistentTangent=False)
        model.addObject('LinearSolverConstraintCorrection')

        # A stiffer membrane at the bottom of the robot
        model.addObject('BoxROI', name="membraneBox", box=scene_unit([0 * mm, 0 * mm, -0.1 * mm, 150 * mm, -100 * mm, 0.1 * mm]),
                        computeTetrahedra=False, drawBoxes=True)
        with model.addChild("membrane") as membrane:
            membrane.addObject('TriangleSetTopologyContainer', name="topology", position="@../membraneBox.pointsInROI",
                               triangles="@../membraneBox.trianglesInROI", edges="@../membraneBox.edgesInROI")
            membrane.addObject('TriangleFEMForceField', name="membraneFEM", method="large", youngModulus=scene_unit(5000, kPa), poissonRatio=0.49)

        for name, mesh in cavities.items():
            with model.addChild(name) as cavity:
                cavity.addObject('MeshSTLLoader', name="loader", filename=os.path.join(mesh_directory, mesh))
                cavity.addObject('MeshTopology', name="topology", src="@loader")
                cavity.addObject('MechanicalObject', template="Vec3", name="cavity_state")
                cavity.addObject('SurfacePressureConstraint', name="pressure", triangles="@topology.triangles", valueType="volumeGrowth", value=0)
                cavity.addObject('BarycentricMapping', input="@../state", output="@cavity_state", mapForces=False, mapMasses=False)

        with model.addChild("collision") as collision:
            collision.addObject('MeshSTLLoader', name="loader", filename=os.path.join(mesh_directory, "quadriped_collision.stl"))
            collision.addObject('TriangleSetTopologyContainer', name="topology", position="@loader.position", triangles="@loader.triangles")
            collision.addObject('MechanicalObject', template="Vec3", name="collision_state")
            collision.addObject('TriangleCollisionModel', group=0)
            collision.addObject('LineCollisionModel', group=0)
            collision.addObject('PointCollisionModel', group=0)
            collision.addObject('BarycentricMapping', input="@../state", output="@collision_state")

        with model.addChild("visual") as visual:
            visual.addObject('MeshSTLLoader', name="loader", filename=os.path.join(mesh_directory, "quadriped_collision.stl"))
            visual.addObject('OglModel', name="model", src="@loader", color=[0.7, 0.7, 0.7, 0.6])
            visual.addObject('BarycentricMapping', input="@../state", output="@model")

    with rootNode.addChild("plane") as plane:
        # in the share directory of SOFA
        placement = dict(rotation=[90, 0, 0], translation=scene_unit([0 * mm, 35 * mm, -1 * mm]), scale=15)
        plane.addObject('MeshOBJLoader', name="loader", filename="mesh/floorFlat.obj", triangulate=True, **placement)
        plane.addObject('MeshTopology', src="@loader")
        plane.addObject('MechanicalObject', src="@loader")
        plane.addObject('TriangleCollisionModel', simulated=False, moving=False, group=1)
        plane.addObject('LineCollisionModel', simulated=False, moving=False, group=1)
        plane.addObject('PointCollisionModel', simulated=False, moving=False, group=1)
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

    Sofa.Gui.GUIManager.Init("MultiGait", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
