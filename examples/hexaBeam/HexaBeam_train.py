"""
Compute the reduced model used by HexaBeam_reduced.py. Run with: python HexaBeam_train.py

There is one simulation for each combination of pulled cables. The motions and the tolerances are those of the reduction
of this beam with the previous API of mor.
"""
import os

from Sofa.Units.Definitions import mm

import HexaBeam
import mor
from mor.excitations import Ramp, all_combinations

pulls = [Ramp(f"{name}/cable", increment=HexaBeam.scene_unit(1, mm), maximum=HexaBeam.scene_unit(5, mm), steps_per_increment=5)
         for name in HexaBeam.cables]
excitation = all_combinations(pulls)
nb_steps = pulls[0].nb_steps + 20

if __name__ == "__main__":
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), "HexaBeam_model")
    mor.train(HexaBeam.createScene, "M1", output, excitation=excitation, nb_steps=nb_steps, sampling_period=1,
              nb_processes=4, space=mor.POD(tolerance=1e-3), hyper_reduction=mor.ElementSampling(tolerance=0.05))
