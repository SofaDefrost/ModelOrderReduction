"""
Compute the reduced models used by PinchingFingers_reduced.py. Run with: python PinchingFingers_train.py

It requires the plugin SoftRobots. There is one training for each finger, always in the complete scene: each finger learns
its deformations under the contact with the other one, which is not reduced. The cables are actuated by the scene, so there
is no excitation. Their displacements are not the ones of PinchingFingers.py, but they cover the same range.
"""
import functools
import multiprocessing
import os

import numpy as np
from Sofa.Units.Definitions import mm, s

import PinchingFingers
import mor

excitation = None
nb_steps = 800


def training_displacements(time):
    """
    The fingers close and open twice, while the difference between the cables oscillates. The first time, they grip the
    ball before the platform goes down, then release it. The second time, they pinch each other
    """
    time = time / PinchingFingers.scene_unit(1, s)
    closed = np.interp(time, [0, 1, 3.5, 4.2, 4.7, 5.7, 7.2, 8], [0, 15, 18, 0, 0, 15, 18, 6])
    difference = 2.5 * min(closed / 15, 1) * np.sin(2 * np.pi * time / 1.3)
    return PinchingFingers.scene_unit(max(closed + difference, 0), mm), PinchingFingers.scene_unit(max(closed - difference, 0), mm)


create_scene = functools.partial(PinchingFingers.createScene, displacements=training_displacements)


def train(finger):
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), f"PinchingFingers_{finger}_model")
    mor.train(create_scene, finger, output, excitation=excitation, nb_steps=nb_steps, sampling_period=2,
              space=mor.POD(tolerance=1e-3), hyper_reduction=mor.ElementSampling(tolerance=1e-2))


if __name__ == "__main__":
    # The two trainings are independent. A forked process would inherit the state of SOFA: start new ones
    with multiprocessing.get_context("spawn").Pool(2) as pool:
        pool.map(train, ["left", "right"])
