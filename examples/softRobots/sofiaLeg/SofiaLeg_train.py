"""
Compute the reduced model used by SofiaLeg_reduced.py. Run with: python SofiaLeg_train.py

The actuator moves along the circle followed when the robot walks. The motion and the tolerances are those of the
reduction of this leg with the previous API of mor.
"""
import os

import mor
import SofiaLeg
from mor.excitations import Circle

excitation = Circle("/SofiaLeg_actuator/actuatorState", radius=SofiaLeg.actuator_radius, increment=0.05, maximum=6.4,
                    steps_per_increment=3)
nb_steps = excitation.nb_steps

if __name__ == "__main__":
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SofiaLeg_model")
    mor.train(SofiaLeg.createScene, "SofiaLeg", output, excitation=excitation, nb_steps=nb_steps, sampling_period=3,
              space=mor.POD(tolerance=1e-3), hyper_reduction=mor.ElementSampling(tolerance=0.05))
