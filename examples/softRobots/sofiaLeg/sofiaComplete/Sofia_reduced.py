"""
Reduced version of Sofia.py: the six legs use the same reduced model, computed by Sofia_train.py. The original scene
is not modified.
"""
import os
import sys

directory = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, directory)

import mor
import Sofia


def createScene(root):
    Sofia.createScene(root)
    model = mor.ReducedModel.load(os.path.join(directory, "Sofia_leg_model"))
    # The contacts are Lagrangian constraints: they add nothing to the projected matrices, the Jacobians stay constant
    for index in range(len(Sofia.leg_positions)):
        mor.apply(root.sofia.getChild(f"leg{index}"), model, constant_jacobians=True)
    return root


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("Sofia_reduced", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
