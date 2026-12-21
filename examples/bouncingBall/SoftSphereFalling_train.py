"""
Compute the reduced model used by SoftSphereFalling_reduced.py. Run with: python SoftSphereFalling_train.py

Nothing is excited: the sphere falls by itself. As it is free, the translations are added to the deformation modes.
"""
import os

import mor
import SoftSphereFalling

excitation = None
nb_steps = 2000

if __name__ == "__main__":
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SoftSphereFalling_model")
    mor.train(SoftSphereFalling.createScene, "sphere", output, excitation=excitation, nb_steps=nb_steps, sampling_period=10,
              space=mor.POD(tolerance=1e-3, translations="xyz"), hyper_reduction=mor.ElementSampling(tolerance=0.05))
