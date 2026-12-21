"""
Compute the reduced model used by LiverHyperElastic_reduced.py. Run with: python LiverHyperElastic_train.py

The actuator moves along a circle. The motion is that of the reduction of this liver with the previous API of mor. The
tolerance of the element sampling is tighter: with 0.05, the error on the motion was above 15%.
"""
import os

from Sofa.Units.Definitions import cm

import Liver
import LiverHyperElastic
import mor
from mor.excitations import Circle

excitation = Circle("/actuator/actuatorState", radius=Liver.scene_unit(0.4, cm), increment=0.4, maximum=6.2,
                    steps_per_increment=5)
nb_steps = excitation.nb_steps + 20

if __name__ == "__main__":
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), "LiverHyperElastic_model")
    mor.train(LiverHyperElastic.createScene, "liver", output, excitation=excitation, nb_steps=nb_steps, sampling_period=1,
              space=mor.POD(tolerance=1e-3), hyper_reduction=mor.ElementSampling(tolerance=1e-2))
