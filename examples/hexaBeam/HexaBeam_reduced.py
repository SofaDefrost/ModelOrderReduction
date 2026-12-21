"""
Reduced version of HexaBeam.py. The original scene is not modified.

It requires the plugin SoftRobots.
"""
import os
import sys

directory = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, directory)

import HexaBeam
import mor


def createScene(root):
    HexaBeam.createScene(root)
    # All the mappings are linear, and there is no contact: the Jacobians are constant
    mor.apply(root.M1, os.path.join(directory, "HexaBeam_model"), constant_jacobians=True)
    return root


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("HexaBeam_reduced", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
