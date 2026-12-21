"""
Reduced version of PinchingFingers.py: two reduced models interact through contacts. The original scene is not modified.

It requires the plugin SoftRobots. Each finger has its own model: the modes depend on the orientation of the finger.
"""
import os
import sys

directory = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, directory)

import PinchingFingers
import mor


def createScene(root, **options):
    PinchingFingers.createScene(root, **options)
    # The contacts are Lagrangian constraints: they add nothing to the projected matrices, the Jacobians stay constant
    for finger, model in ((root.left, "PinchingFingers_left_model"), (root.right, "PinchingFingers_right_model")):
        mor.apply(finger, os.path.join(directory, model), constant_jacobians=True)
    return root


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("PinchingFingers_reduced", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
