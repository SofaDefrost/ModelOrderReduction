"""
A leg of the robot Sofia, moved by springs attached to points following an actuator. Without SPLIB.
"""
import os

from Sofa.Units.Definitions import kg, kPa, m, mm, s
from Sofa.Units.UnitSystem import MechanicalUnitSystem

scene_unit = MechanicalUnitSystem(s, mm, kg)

mesh_directory = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mesh")

# Radius of the circle followed by the actuator when the leg walks
actuator_radius = scene_unit(14, mm)


def oriented_box(points, thickness):
    """Data orientedBox of BoxROI: three corners of a face, and the thickness"""
    return scene_unit([coordinate * mm for point in points for coordinate in point] + [thickness * mm])


def add_leg(parent, name="SofiaLeg", with_visual=True):
    """
    Add a leg, and the node containing its actuator, named after it.

    :return: The node of the leg, and the MechanicalObject of the actuator
    """
    with parent.addChild(name) as leg:
        leg.addObject('EulerImplicitIntegrationScheme')
        leg.addObject('SparseLDLSolver', template="CompressedRowSparseMatrixMat3x3")
        leg.addObject('MeshVTKLoader', name="loader", filename=os.path.join(mesh_directory, "sofia_leg.vtu"))
        leg.addObject('TetrahedronSetTopologyContainer', name="topology", position="@loader.position", tetrahedra="@loader.tetrahedra")
        leg.addObject('MechanicalObject', template="Vec3", name="state")
        leg.addObject('UniformMass', totalMass=scene_unit(0.01, kg))
        leg.addObject('CorotationalFEMForceField', template="Vec3,Tetrahedron", name="fem", youngModulus=scene_unit(300, kPa), poissonRatio=0.45, consistentTangent=False)

        # The top of the leg is fixed
        leg.addObject('BoxROI', name="top", orientedBox=oriented_box([[-12, 53, 0], [12, 53, 0], [12, 64, 0]], 16), drawBoxes=True)
        leg.addObject('FixedProjectiveConstraint', indices="@top.indices")
        # The middle of the leg is moved by the actuator
        leg.addObject('BoxROI', name="middle", orientedBox=oriented_box([[-2.5, -8.5, 0], [2.5, -8.5, 0], [2.5, -3.5, 0]], 18), drawBoxes=True)

        if with_visual:
            with leg.addChild("visual") as visual:
                visual.addObject('MeshSTLLoader', name="loader", filename=os.path.join(mesh_directory, "sofia_leg.stl"))
                visual.addObject('OglModel', name="model", src="@loader")
                visual.addObject('BarycentricMapping', input="@../state", output="@model")

    with parent.addChild(name + "_actuator") as actuator:
        actuator.addObject('MechanicalObject', template="Vec3", name="actuatorState", position=f"@../{name}/middle.pointsInROI",
                           showObject=True, showObjectScale=5)

    # Created once the actuator exists, so that the link to it does not depend on the position of the leg in the graph
    leg.addObject('RestShapeSpringsForceField', name="actuatorSpring", points="@middle.indices", external_points=[0, 1, 2],
                  external_rest_shape=actuator.actuatorState.getLinkPath(), stiffness=scene_unit(1e8, kg / s**2))

    return leg, actuator.actuatorState


def createScene(rootNode):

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
            'Sofa.Component.SolidMechanics.Spring',
            'Sofa.Component.StateContainer',
            'Sofa.Component.Topology.Container.Dynamic',
            'Sofa.Component.Visual',
            'Sofa.GL.Component.Rendering3D'
            ])

    rootNode.addObject('VisualStyle', displayFlags="showVisualModels showBehaviorModels showForceFields")

    add_leg(rootNode)

    return rootNode


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("SofiaLeg", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
