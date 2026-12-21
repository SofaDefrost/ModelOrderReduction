"""
Compute the reduced model used by DiamondRobot_reduced.py. Run with: python DiamondRobot_train.py

There is one simulation for each combination of pulled cables. The motions and the tolerances are those of the reduction
of this robot with the previous API of mor.
"""
import os

from Sofa.Units.Definitions import mm

import DiamondRobot
import mor
from mor.excitations import Ramp, all_combinations

pulls = [Ramp(f"{name}/cable", increment=DiamondRobot.scene_unit(5, mm), maximum=DiamondRobot.scene_unit(40, mm))
         for name in DiamondRobot.cables]
excitation = all_combinations(pulls)
nb_steps = pulls[0].nb_steps

if __name__ == "__main__":
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), "DiamondRobot_model")
    mor.train(DiamondRobot.createScene, "robot", output, excitation=excitation,
              nb_steps=nb_steps, sampling_period=5, nb_processes=4,
              space=mor.POD(tolerance=1e-3), hyper_reduction=mor.ElementSampling(tolerance=0.05))
