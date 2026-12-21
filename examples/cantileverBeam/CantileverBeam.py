"""
Aluminium cantilever beam, clamped at one end, with a load on its free end whose direction turns around the beam.

The material is linear elastic (small strains): the load is chosen so that the strains stay small (tip deflection of
1.4 % of the length, stress below the yield stress of aluminium alloys, about 270 MPa). The color shows the von Mises stress.
"""
import numpy as np
from Sofa.Units.Definitions import GPa, MPa, kg, kN, m, s
from Sofa.Units.UnitSystem import MechanicalUnitSystem

import Sofa
import SofaRuntime

scene_unit = MechanicalUnitSystem(s, m, kg)

length, width = scene_unit(1, m), scene_unit(0.1, m)
young_modulus, poisson_ratio, density = scene_unit(70, GPa), 0.33, scene_unit(2700, kg / m**3)

# Number of nodes along the length, and in each direction of the cross-section
resolution = (81, 9, 9)

# Load on the free end. Tip deflection of a slender beam: F L^3 / (3 E I), with I = w^4 / 12
load = scene_unit(25, kN)
load_period = scene_unit(4, s)


def tip_force(time):
    """Load turning around the beam, after it has increased smoothly during the first quarter turn"""
    angle = 2 * np.pi * time / load_period
    amplitude = load * np.sin(min(angle, np.pi / 2))**2
    return [0, -amplitude * np.cos(angle), amplitude * np.sin(angle)]


GPU_SOLVER_PLUGIN, GPU_SOLVER = "SofaCUDALinearSolver", "CUDASparseCholeskySolverCUDSS"


def gpu_solver_available():
    """The plugin SofaCUDALinearSolver exists, and has been built with cuDSS"""
    if SofaRuntime.findPlugin(GPU_SOLVER_PLUGIN) == "":
        return False
    SofaRuntime.importPlugin(GPU_SOLVER_PLUGIN)
    return any(entry.className == GPU_SOLVER for entry in Sofa.Core.ObjectFactory.components)


class TurningLoad(Sofa.Core.Controller):
    def __init__(self, *args, force_field, **kwargs):
        Sofa.Core.Controller.__init__(self, *args, **kwargs)
        self.force_field = force_field

    def onAnimateBeginEvent(self, event):
        self.force_field.totalForce.value = tip_force(self.getContext().getTime())


def createScene(rootNode, turning_load=True):
    """
    :param turning_load: Without it, the tip load is null: it can be set by changing beam.tip_load.totalForce
    """
    rootNode.gravity = [0, -scene_unit(9.81, m / s**2), 0]
    rootNode.dt = scene_unit(0.02, s)

    gpu_solver = gpu_solver_available()
    with rootNode.addChild("plugins") as plugins:
        plugins.addObject('RequiredPlugin', pluginName=([GPU_SOLVER_PLUGIN] if gpu_solver else []) + [
            'Sofa.Component.Constraint.Projective',
            'Sofa.Component.Engine.Select',
            'Sofa.Component.IntegrationScheme.Backward',
            'Sofa.Component.LinearSolver.Direct',
            'Sofa.Component.Mass',
            'Sofa.Component.MechanicalLoad',
            'Sofa.Component.SolidMechanics.FEM.Elastic',
            'Sofa.Component.StateContainer',
            'Sofa.Component.Topology.Container.Grid',
            'Sofa.Component.Visual'
            ])

    rootNode.addObject('DefaultAnimationLoop')
    rootNode.addObject('VisualStyle', displayFlags="showBehaviorModels")

    with rootNode.addChild("beam") as beam:
        beam.addObject('EulerImplicitIntegrationScheme', rayleighStiffness=0.01, rayleighMass=0.01)
        # Sparse Cholesky factorization on the GPU if possible, otherwise on the CPU
        beam.addObject(GPU_SOLVER if gpu_solver else 'SparseLDLSolver', template="CompressedRowSparseMatrixMat3x3")
        beam.addObject('RegularGridTopology', name="grid", n=resolution,
                       min=[0, -width / 2, -width / 2], max=[length, width / 2, width / 2])
        beam.addObject('MechanicalObject', template="Vec3", name="state")

        beam.addObject('NodalMassDensity', property=density)
        beam.addObject('FEMMass', template="Vec3,Hexahedron", topology="@grid")
        fem = beam.addObject('LinearSmallStrainFEMForceField', template="Vec3,Hexahedron", name="fem",
                             youngModulus=young_modulus, poissonRatio=poisson_ratio)

        margin = width / 100
        beam.addObject('BoxROI', name="clamped", box=[-margin, -width, -width, margin, width, width])
        beam.addObject('FixedProjectiveConstraint', indices="@clamped.indices")
        beam.addObject('BoxROI', name="tip", box=[length - margin, -width, -width, length + margin, width, width])
        tip_load = beam.addObject('ConstantForceField', name="tip_load", indices="@tip.indices", totalForce=[0, 0, 0])

        beam.addObject('VonMisesStress', template="Vec3,Hexahedron", name="stress", topology="@grid",
                       stressEvaluator=fem.getLinkPath(), colorMap="Blue to Red", fixedRange=True,
                       minStress=0, maxStress=scene_unit(250, MPa))

        if turning_load:
            beam.addObject(TurningLoad(name="turning_load", force_field=tip_load))

    return rootNode


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("CantileverBeam", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
