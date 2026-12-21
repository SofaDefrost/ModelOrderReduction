"""
Silicone robot actuated by four cables. Without STLIB.

It requires the plugin SoftRobots.
"""
import os

from Sofa.Units.Definitions import kg, kPa, m, mm, s
from Sofa.Units.UnitSystem import MechanicalUnitSystem

scene_unit = MechanicalUnitSystem(s, mm, kg)

mesh_directory = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mesh")
mesh_placement = dict(rotation=[90, 0, 0], translation=[0, 0, scene_unit(35, mm)])

# Name of each cable, and horizontal direction from the center to the arm it pulls
cables = {"north": (0, 1), "west": (-1, 0), "south": (0, -1), "east": (1, 0)}
cable_attachment_radius = scene_unit(97, mm)
cable_attachment_height = scene_unit(45, mm)
cable_pull_point_radius = scene_unit(10, mm)
cable_pull_point_height = scene_unit(30, mm)


def createScene(rootNode, hyperelastic=False):
    """
    :param hyperelastic: Saint Venant-Kirchhoff material, instead of the linear corotational one
    """
    rootNode.gravity = [0, 0, -scene_unit(9.81, m / s**2)]
    rootNode.dt = scene_unit(0.1 if hyperelastic else 1, s)

    with rootNode.addChild("plugins") as plugins:
        plugins.addObject('RequiredPlugin', pluginName=[
            'SoftRobots',
            'Sofa.Component.AnimationLoop',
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
            'Sofa.Component.SolidMechanics.FEM.HyperElastic',
            'Sofa.Component.StateContainer',
            'Sofa.Component.Topology.Container.Dynamic',
            'Sofa.Component.Visual',
            'Sofa.GL.Component.Rendering3D'
            ])

    rootNode.addObject('VisualStyle', displayFlags="showVisualModels showInteractionForceFields")
    rootNode.addObject('FreeMotionAnimationLoop')
    rootNode.addObject('BlockGaussSeidelConstraintSolver', tolerance=1e-6, maxIterations=1000)

    with rootNode.addChild("robot") as robot:

        robot.addObject('EulerImplicitIntegrationScheme', **(dict(rayleighStiffness=0.1, rayleighMass=0.1) if hyperelastic else {}))
        robot.addObject('SparseLDLSolver', template="CompressedRowSparseMatrixMat3x3")

        robot.addObject('MeshVTKLoader', name="loader", filename=os.path.join(mesh_directory, "diamond_4k_tet.vtu"), **mesh_placement)
        robot.addObject('TetrahedronSetTopologyContainer', name="topology", position="@loader.position", tetrahedra="@loader.tetrahedra")
        robot.addObject('MechanicalObject', template="Vec3", name="state")
        robot.addObject('UniformMass', totalMass=scene_unit(0.5, kg))
        young_modulus, poisson_ratio = scene_unit(450, kPa), 0.45
        if hyperelastic:
            mu = young_modulus / (2 * (1 + poisson_ratio))
            lame = young_modulus * poisson_ratio / ((1 + poisson_ratio) * (1 - 2 * poisson_ratio))
            robot.addObject('TetrahedronHyperelasticityFEMForceField', name="fem", materialName="StVenantKirchhoff", ParameterSet=[mu, lame])
        else:
            # With the consistent tangent, the robot jitters: there is only one Newton iteration per time step, which is large
            robot.addObject('CorotationalFEMForceField', template="Vec3,Tetrahedron", name="fem", youngModulus=young_modulus, poissonRatio=poisson_ratio, consistentTangent=False)

        robot.addObject('BoxROI', name="box", box=scene_unit([-15 * mm, -15 * mm, -40 * mm, 15 * mm, 15 * mm, 10 * mm]), drawBoxes=True)
        robot.addObject('FixedProjectiveConstraint', indices="@box.indices")

        for name, (x, y) in cables.items():
            with robot.addChild(name) as cable:
                cable.addObject('MechanicalObject', template="Vec3", name="cable_state",
                                position=[x * cable_attachment_radius, y * cable_attachment_radius, cable_attachment_height])
                cable.addObject('CableConstraint', name="cable", indices=[0], hasPullPoint=True, valueType="displacement", value=0,
                                pullPoint=[x * cable_pull_point_radius, y * cable_pull_point_radius, cable_pull_point_height])
                cable.addObject('BarycentricMapping', input="@../state", output="@cable_state", mapForces=False, mapMasses=False)

        robot.addObject('LinearSolverConstraintCorrection')

        with robot.addChild("visual") as visual:
            visual.addObject('MeshSTLLoader', name="loader", filename=os.path.join(mesh_directory, "surface.stl"), **mesh_placement)
            visual.addObject('OglModel', name="model", src="@loader", color=[0.7, 0.7, 0.7, 0.7], updateNormals=False)
            visual.addObject('BarycentricMapping', input="@../state", output="@model")

    return rootNode


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("DiamondRobot", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
