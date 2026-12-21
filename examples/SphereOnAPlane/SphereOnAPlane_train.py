"""
Compute the reduced model used by SphereOnAPlane_reduced.py. Run with: python SphereOnAPlane_train.py

Nothing is excited: the sphere falls on the plane, then slides and rolls until its edge. The points in contact change
quickly, hence each time step is recorded. There are three simulations: the last one records the contact forces, to
compute the contact modes. It takes about 15 minutes: the original contacts are slow to solve.
"""
import os

import mor
import SphereOnAPlane

excitation = None
nb_steps = 130

if __name__ == "__main__":
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), "SphereOnAPlane_model")
    mor.train(SphereOnAPlane.createScene, "sphere", output, excitation=excitation, nb_steps=nb_steps, sampling_period=1,
              space=mor.POD(tolerance=1e-3, translations="xyz"), hyper_reduction=mor.ElementSampling(tolerance=0.005),
              contact_reduction=mor.NonnegativeFactorization(tolerance=0.1))
