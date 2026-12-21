"""
Compute the reduced models used by CrossedBeams_reduced.py. Run with: python CrossedBeams_train.py

There is one training for each beam, always in the complete scene: each beam learns its deformations under the contact
with the other one, which is not reduced. The load is part of the scene, so there is no excitation. It is not the one of
CrossedBeams.py: the trained loads cover all the combinations of a vertical and a lateral load.
"""
import functools
import multiprocessing
import os

import numpy as np

import CrossedBeams
import mor

excitation = None
nb_steps = 400


def training_load(time):
    """The lateral load oscillates while the vertical one slowly increases, then decreases"""
    phase = np.pi * time / CrossedBeams.scene_unit(4, CrossedBeams.s)
    return [0, -1.1 * CrossedBeams.vertical_load * np.sin(phase)**2, 1.1 * CrossedBeams.lateral_load * np.sin(10 * phase)]


create_scene = functools.partial(CrossedBeams.createScene, load=training_load)


def train(beam):
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"CrossedBeams_{beam}_model")
    mor.train(create_scene, beam, output, excitation=excitation, nb_steps=nb_steps, sampling_period=2,
              space=mor.POD(tolerance=1e-3), hyper_reduction=mor.ElementSampling(tolerance=1e-2))


if __name__ == "__main__":
    # The two trainings are independent. A forked process would inherit the state of SOFA: start new ones
    with multiprocessing.get_context("spawn").Pool(2) as pool:
        pool.map(train, ["upper", "lower"])
