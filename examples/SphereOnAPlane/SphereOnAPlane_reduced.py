"""
Reduced version of SphereOnAPlane.py. The original scene is not modified.

The contact forces are reduced too: there is one constraint per contact mode, instead of one per contact point.

The friction can be different from the training, but the result is less accurate. With more friction, the sphere can turn
further than in the training: it then sinks into the plane, as its new points of contact are not in the contact modes.
"""
import os
import sys

directory = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, directory)

import mor
import SphereOnAPlane


def createScene(root, friction=SphereOnAPlane.default_friction):
    SphereOnAPlane.createScene(root, friction)
    # The contacts are Lagrangian constraints: they add nothing to the projected matrices, the Jacobians stay constant
    mor.apply(root.sphere, os.path.join(directory, "SphereOnAPlane_model"), constant_jacobians=True)
    return root


def main():
    import Sofa.Gui
    import Sofa.Simulation
    import SofaImGui

    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    Sofa.Gui.GUIManager.Init("SphereOnAPlane_reduced", "imgui")
    Sofa.Gui.GUIManager.createGUI(root, __file__)
    Sofa.Gui.GUIManager.SetDimension(1920, 1080)
    Sofa.Gui.GUIManager.MainLoop(root)
    Sofa.Gui.GUIManager.closeGUI()


if __name__ == "__main__":
    main()
