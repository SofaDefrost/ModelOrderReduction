"""
Finger actuated by a cable. Without STLIB.

It requires the plugin SoftRobots.
"""
import os

from Sofa.Units.Definitions import kg, kPa, m, mm, s
from Sofa.Units.UnitSystem import MechanicalUnitSystem

scene_unit = MechanicalUnitSystem(s, mm, kg)

mesh_directory = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mesh")

# Points of the cable, from the base of the finger to its tip, and back
cable_path = scene_unit([[x * mm, 12.5 * mm, 2.5 * mm] for x in (-17.5, -32.5, -47.5, -62.5, -77.5)]
                        + [[-83.5 * mm, 12.5 * mm, 4.5 * mm], [-85.5 * mm, 12.5 * mm, 6.5 * mm],
                           [-85.5 * mm, 12.5 * mm, 8.5 * mm], [-83.5 * mm, 12.5 * mm, 10.5 * mm]]
                        + [[x * mm, 12.5 * mm, 12.5 * mm] for x in (-77.5, -62.5, -47.5, -32.5, -17.5)])


def createScene(rootNode):

    rootNode.gravity = [0, -scene_unit(9.81, m / s**2), 0]
    rootNode.dt = scene_unit(0.01, s)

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
            'Sofa.Component.StateContainer',
            'Sofa.Component.Topology.Container.Dynamic',
            'Sofa.Component.Visual',
            'Sofa.GL.Component.Rendering3D'
            ])

    rootNode.addObject('VisualStyle', displayFlags="showVisualModels showBehaviorModels showInteractionForceFields")
    rootNode.addObject('FreeMotionAnimationLoop')
    rootNode.addObject('BlockGaussSeidelConstraintSolver', maxIterations=1000, tolerance=1e-3)

    with rootNode.addChild("finger") as finger:
        finger.addObject('EulerImplicitIntegrationScheme')
        finger.addObject('SparseLDLSolver', template="CompressedRowSparseMatrixMat3x3")
        finger.addObject('MeshVTKLoader', name="loader", filename=os.path.join(mesh_directory, "finger.vtk"))
        finger.addObject('TetrahedronSetTopologyContainer', name="topology", position="@loader.position", tetrahedra="@loader.tetrahedra")
        finger.addObject('MechanicalObject', template="Vec3", name="state")
        finger.addObject('UniformMass', totalMass=scene_unit(0.05, kg))
        finger.addObject('CorotationalFEMForceField', template="Vec3,Tetrahedron", name="fem", youngModulus=scene_unit(600, kPa), poissonRatio=0.45, consistentTangent=False)

        finger.addObject('BoxROI', name="box", box=scene_unit([-15 * mm, 0 * mm, 0 * mm, 5 * mm, 10 * mm, 15 * mm]), drawBoxes=True)
        finger.addObject('FixedProjectiveConstraint', indices="@box.indices")

        with finger.addChild("cable") as cable:
            cable.addObject('MechanicalObject', template="Vec3", name="cable_state", position=cable_path)
            cable.addObject('CableConstraint', name="cable", indices=list(range(len(cable_path))), valueType="displacement",
                            value=0, pullPoint=scene_unit([0 * mm, 12.5 * mm, 2.5 * mm]))
            cable.addObject('BarycentricMapping', input="@../state", output="@cable_state")

        finger.addObject('LinearSolverConstraintCorrection')

        with finger.addChild("visual") as visual:
            visual.addObject('MeshSTLLoader', name="loader", filename=os.path.join(mesh_directory, "finger.stl"))
            visual.addObject('OglModel', name="model", src="@loader", color=[0.7, 0.7, 0.7, 0.7])
            visual.addObject('BarycentricMapping', input="@../state", output="@model")

    return rootNode


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("Finger", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
