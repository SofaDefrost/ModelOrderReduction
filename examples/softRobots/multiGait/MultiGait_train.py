"""
Compute the reduced model used by MultiGait_reduced.py. Run with: python MultiGait_train.py

There is one simulation for each combination of inflated cavities. The motions are those of the reduction of this
robot with the previous API of mor. The tolerance of the element sampling is tighter: with 0.05, the error on the
motion was above 15%. As the robot is free, the translations are added to the deformation modes.
"""
import os

import MultiGait
import mor
from mor.excitations import Ramp, all_combinations

# Volume growth of the cavities, in mm^3
inflations = [Ramp(name, increment=350 if name == "centerCavity" else 200, maximum=3500 if name == "centerCavity" else 2000,
                   steps_per_increment=2)
              for name in MultiGait.cavities]
excitation = all_combinations(inflations)
nb_steps = inflations[0].nb_steps + 20

if __name__ == "__main__":
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), "MultiGait_model")
    mor.train(MultiGait.createScene, "model", output, excitation=excitation, nb_steps=nb_steps, sampling_period=1,
              nb_processes=8, space=mor.POD(tolerance=1e-3, translations="xyz"),
              hyper_reduction=mor.ElementSampling(tolerance=1e-2))
