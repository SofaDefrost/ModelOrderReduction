"""
Beam of hexahedra, actuated by two cables.

It requires the plugin SoftRobots.
"""
from Sofa.Units.Definitions import kg, kPa, m, mm, s
from Sofa.Units.UnitSystem import MechanicalUnitSystem

scene_unit = MechanicalUnitSystem(s, mm, kg)

# Name of each cable, and its pull point. Both are attached at the tip of the beam
cables = {"cableNodeTip": [-7.5, 10, 18.5], "cableNodeSide": [1, 10, 18.5]}


def createScene(rootNode):

    rootNode.gravity = [0, -scene_unit(9.81, m / s**2), 0]
    rootNode.dt = scene_unit(0.02, s)

    with rootNode.addChild("plugins") as plugins:
        plugins.addObject('RequiredPlugin', pluginName=[
            'SoftRobots',
            'Sofa.Component.AnimationLoop',
            'Sofa.Component.Constraint.Lagrangian.Correction',
            'Sofa.Component.Constraint.Lagrangian.Solver',
            'Sofa.Component.Constraint.Projective',
            'Sofa.Component.IntegrationScheme.Backward',
            'Sofa.Component.LinearSolver.Direct',
            'Sofa.Component.Mapping.Linear',
            'Sofa.Component.Mass',
            'Sofa.Component.SolidMechanics.FEM.Elastic',
            'Sofa.Component.StateContainer',
            'Sofa.Component.Topology.Container.Grid',
            'Sofa.Component.Visual'
            ])

    rootNode.addObject('VisualStyle', displayFlags="showBehaviorModels showForceFields")
    rootNode.addObject('FreeMotionAnimationLoop')
    rootNode.addObject('BlockGaussSeidelConstraintSolver', tolerance=1e-12, maxIterations=10000)

    with rootNode.addChild("M1") as beam:
        beam.addObject('EulerImplicitIntegrationScheme', rayleighStiffness=0.1, rayleighMass=0.1)
        beam.addObject('SparseLDLSolver', template="CompressedRowSparseMatrixMat3x3")
        beam.addObject('RegularGridTopology', name="topology", nx=4, ny=4, nz=20,
                       min=scene_unit([-9 * mm, 0 * mm, 0 * mm]), max=scene_unit([-6 * mm, 3 * mm, 19 * mm]))
        beam.addObject('MechanicalObject', template="Vec3", name="state")
        beam.addObject('UniformMass', totalMass=scene_unit(0.1, kg))
        beam.addObject('HexahedronFEMForceField', name="FEM", youngModulus=scene_unit(4000, kPa), poissonRatio=0.3, method="large")
        # The first layer of the grid
        beam.addObject('FixedProjectiveConstraint', indices=list(range(16)))

        for name, pull_point in cables.items():
            with beam.addChild(name) as cable:
                cable.addObject('MechanicalObject', template="Vec3", name="cable_state", position=scene_unit([-7.5 * mm, 1.5 * mm, 18.5 * mm]))
                cable.addObject('CableConstraint', name="cable", indices=[0], pullPoint=scene_unit([x * mm for x in pull_point]),
                                valueType="displacement", value=0)
                cable.addObject('BarycentricMapping', input="@../state", output="@cable_state", mapForces=False, mapMasses=False)

        beam.addObject('LinearSolverConstraintCorrection')

    return rootNode


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("HexaBeam", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
