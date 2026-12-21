"""
Compute the reduced model used by DiamondRobotHyperElastic_reduced.py. Run with: python DiamondRobotHyperElastic_train.py

There is one simulation for each combination of pulled cables. The cables are pulled by 10 mm, as in the reduction of
this robot with the previous API of mor: with this material, the robot becomes unstable above 20 mm.
"""
import os

from Sofa.Units.Definitions import mm

import DiamondRobot
import DiamondRobotHyperElastic
import mor
from mor.excitations import Ramp, all_combinations

pulls = [Ramp(f"{name}/cable", increment=DiamondRobot.scene_unit(5, mm), maximum=DiamondRobot.scene_unit(10, mm))
         for name in DiamondRobot.cables]
excitation = all_combinations(pulls)
nb_steps = pulls[0].nb_steps + 20

if __name__ == "__main__":
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), "DiamondRobotHyperElastic_model")
    mor.train(DiamondRobotHyperElastic.createScene, "robot", output, excitation=excitation, nb_steps=nb_steps,
              sampling_period=1, nb_processes=4, space=mor.POD(tolerance=1e-3),
              hyper_reduction=mor.ElementSampling(tolerance=1e-2))
