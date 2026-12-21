"""
Reduced version of MultiGait.py. The original scene is not modified.

It requires the plugin SoftRobots.
"""
import os
import sys

directory = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, directory)

import MultiGait
import mor


def createScene(root):
    MultiGait.createScene(root)
    # The contacts are Lagrangian constraints: they add nothing to the projected matrices, the Jacobians stay constant
    mor.apply(root.model, os.path.join(directory, "MultiGait_model"), constant_jacobians=True)
    return root


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("MultiGait_reduced", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
