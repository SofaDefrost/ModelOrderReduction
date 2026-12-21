"""
Compute the reduced model used by Finger_reduced.py. Run with: python Finger_train.py

The motion is that of the reduction of this finger with the previous API of mor. The tolerance of the element sampling
is tighter: with 0.05, the error on the motion was above 15%.
"""
import os

from Sofa.Units.Definitions import mm

import Finger
import mor
from mor.excitations import Ramp

excitation = Ramp("cable/cable", increment=Finger.scene_unit(5, mm), maximum=Finger.scene_unit(40, mm))
nb_steps = excitation.nb_steps + 20

if __name__ == "__main__":
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Finger_model")
    mor.train(Finger.createScene, "finger", output, excitation=excitation, nb_steps=nb_steps, sampling_period=2,
              space=mor.POD(tolerance=1e-3), hyper_reduction=mor.ElementSampling(tolerance=1e-2))
