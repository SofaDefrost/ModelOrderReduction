"""
Compute the reduced model used by LiverGravity_reduced.py. Run with: python LiverGravity_train.py

Nothing is excited: the liver moves only because of the gravity.
"""
import os

import LiverGravity
import mor

excitation = None
nb_steps = 100

if __name__ == "__main__":
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), "LiverGravity_model")
    mor.train(LiverGravity.createScene, "liver", output, excitation=excitation, nb_steps=nb_steps, sampling_period=1,
              space=mor.POD(tolerance=1e-3), hyper_reduction=mor.ElementSampling(tolerance=0.05))
