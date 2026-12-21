"""Reduced version of SoftSphereFalling.py. The original scene is not modified."""
import os
import sys

directory = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, directory)

import mor
import SoftSphereFalling


def createScene(root):
    SoftSphereFalling.createScene(root)
    # The contacts are Lagrangian constraints: they add nothing to the projected matrices, the Jacobians stay constant
    mor.apply(root.sphere, os.path.join(directory, "SoftSphereFalling_model"), constant_jacobians=True)
    return root


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("SoftSphereFalling_reduced", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
