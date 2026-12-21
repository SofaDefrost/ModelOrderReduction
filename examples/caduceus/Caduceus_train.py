"""
Compute the reduced model used by Caduceus_reduced.py. Run with: python Caduceus_train.py

Nothing is excited: the snake falls by itself. As it is free, the translations are added to the deformation modes.
The tolerance of the modes is tighter than usual: with 1e-3, there are too few modes for the snake to recover from its
deformation at the impact, held by the contacts with friction.
"""
import os

import Caduceus
import mor

excitation = None
nb_steps = 300

if __name__ == "__main__":
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Caduceus_model")
    mor.train(Caduceus.createScene, "Snake", output, excitation=excitation, nb_steps=nb_steps, sampling_period=2,
              space=mor.POD(tolerance=1e-4, translations="xyz"), hyper_reduction=mor.ElementSampling(tolerance=1e-2))
