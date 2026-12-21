"""
Reduced version of CrossedBeams.py: two reduced models interact through contacts. The original scene is not modified.

Each beam has its own model. The contacts are still computed on the complete surfaces of the beams.
"""
import os
import sys

directory = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, directory)

import CrossedBeams
import mor


def createScene(root, **options):
    CrossedBeams.createScene(root, **options)
    # The contacts are Lagrangian constraints: they add nothing to the projected matrices, the Jacobians stay constant
    for beam, model in ((root.upper, "CrossedBeams_upper_model"), (root.lower, "CrossedBeams_lower_model")):
        mor.apply(beam, os.path.join(directory, model), constant_jacobians=True)
    return root


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("CrossedBeams_reduced", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
