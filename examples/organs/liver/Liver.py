"""
A liver, fixed at its top, moved by springs attached to points following an actuator.

The variants of the scene are in LiverGravity.py and LiverHyperElastic.py.
"""
import os

from Sofa.Units.Definitions import cm, kg, kPa, m, s
from Sofa.Units.UnitSystem import MechanicalUnitSystem

scene_unit = MechanicalUnitSystem(s, cm, kg)

mesh_directory = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mesh")


def createScene(rootNode, actuated=True, hyperelastic=False):
    """
    :param actuated: Without the actuator, the liver moves only because of the gravity
    :param hyperelastic: Neo-Hookean material, instead of the linear corotational one
    """
    rootNode.gravity = [0, -scene_unit(9.81, m / s**2), 0]
    rootNode.dt = scene_unit(0.01, s)

    with rootNode.addChild("plugins") as plugins:
        plugins.addObject('RequiredPlugin', pluginName=[
            'Sofa.Component.Constraint.Projective',
            'Sofa.Component.Engine.Select',
            'Sofa.Component.IO.Mesh',
            'Sofa.Component.IntegrationScheme.Backward',
            'Sofa.Component.LinearSolver.Direct',
            'Sofa.Component.Mapping.Linear',
            'Sofa.Component.Mass',
            'Sofa.Component.SolidMechanics.FEM.Elastic',
            'Sofa.Component.SolidMechanics.FEM.HyperElastic',
            'Sofa.Component.SolidMechanics.Spring',
            'Sofa.Component.StateContainer',
            'Sofa.Component.Topology.Container.Dynamic',
            'Sofa.Component.Visual',
            'Sofa.GL.Component.Rendering3D'
            ])

    rootNode.addObject('VisualStyle', displayFlags="showVisualModels showBehaviorModels showForceFields")

    with rootNode.addChild("liver") as liver:
        liver.addObject('EulerImplicitIntegrationScheme')
        liver.addObject('SparseLDLSolver', template="CompressedRowSparseMatrixMat3x3")
        liver.addObject('MeshVTKLoader', name="loader", filename=os.path.join(mesh_directory, "liverFine.vtu"))
        liver.addObject('TetrahedronSetTopologyContainer', name="topology", src="@loader")
        liver.addObject('MechanicalObject', template="Vec3", name="state")
        liver.addObject('UniformMass', totalMass=scene_unit(0.3, kg))

        young_modulus, poisson_ratio = scene_unit(500, kPa), 0.3
        if hyperelastic:
            mu = young_modulus / (2 * (1 + poisson_ratio))
            bulk_modulus = young_modulus / (3 * (1 - 2 * poisson_ratio))
            liver.addObject('TetrahedronHyperelasticityFEMForceField', name="fem", materialName="NeoHookean", ParameterSet=[mu, bulk_modulus])
        else:
            liver.addObject('CorotationalFEMForceField', template="Vec3,Tetrahedron", name="fem", youngModulus=young_modulus, poissonRatio=poisson_ratio, consistentTangent=False)

        liver.addObject('BoxROI', name="top", box=scene_unit([0 * cm, 3 * cm, -1 * cm, 2 * cm, 5 * cm, 2 * cm]), drawBoxes=True)
        liver.addObject('FixedProjectiveConstraint', indices="@top.indices")
        liver.addObject('BoxROI', name="actuated", box=scene_unit([-5 * cm, 0 * cm, -0.5 * cm, -4 * cm, 0.5 * cm, 0.5 * cm]), drawBoxes=True)

        with liver.addChild("visual") as visual:
            visual.addObject('MeshOBJLoader', name="loader", filename=os.path.join(mesh_directory, "liver-smoothUV.obj"))
            visual.addObject('OglModel', name="model", src="@loader", color=[0.7, 0.7, 0.7, 0.7])
            visual.addObject('BarycentricMapping', input="@../state", output="@model")

    if actuated:
        with rootNode.addChild("actuator") as actuator:
            actuator.addObject('MechanicalObject', template="Vec3", name="actuatorState", position="@../liver/actuated.pointsInROI")

        # Created once the actuator exists, so that the link to it does not depend on the position of the liver in the graph
        liver.addObject('RestShapeSpringsForceField', name="actuatorSpring", points="@actuated.indices", external_points=list(range(11)),
                        external_rest_shape=actuator.actuatorState.getLinkPath(), stiffness=scene_unit(1e8, kg / s**2))

    return rootNode


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("Liver", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
