"""
Reduced version of CableActuatedSoftCylinder.py: 10 modes, and 70 of the 1980 tetrahedra.

The original scene is not modified. It requires the plugins SoftRobots and SoftRobots.Inverse.
"""
import os
import sys

directory = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, directory)

import CableActuatedSoftCylinder
import mor


def createScene(root):
    CableActuatedSoftCylinder.createScene(root)
    # All the mappings are linear, and there is no contact: the Jacobians are constant
    mor.apply(root.physics, os.path.join(directory, "CableActuatedSoftCylinder_model"), constant_jacobians=True)
    return root


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("CableActuatedSoftCylinder_reduced", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
