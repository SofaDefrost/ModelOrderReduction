"""
Compute the reduced model used by CantileverBeam_reduced.py. Run with: python CantileverBeam_train.py

The material is linear: the response to any load on the free end is a combination of the responses to a vertical load
and to a lateral load. The training simulates only these two loads, increased smoothly, then held.
The force fields are replaced by their reduced stiffness (ConstantStiffness): exact for linear elasticity.
"""
import functools
import os

import numpy as np

import CantileverBeam
import mor

ramp_steps, hold_steps = 25, 25
nb_steps = ramp_steps + hold_steps


def tip_load(direction, node, time):
    """Load on the free end, increased smoothly from 0 to its maximum during ramp_steps, then held"""
    progress = min(time / (ramp_steps * node.getRoot().dt.value), 1)
    amplitude = CantileverBeam.load * np.sin(np.pi / 2 * progress)**2
    node.tip_load.totalForce.value = [amplitude * d for d in direction]


excitation = [functools.partial(tip_load, [0, -1, 0]), functools.partial(tip_load, [0, 0, 1])]
create_scene = functools.partial(CantileverBeam.createScene, turning_load=False)

if __name__ == "__main__":
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), "CantileverBeam_model")
    mor.train(create_scene, "beam", output, excitation=excitation, nb_steps=nb_steps, sampling_period=1,
              nb_processes=2, space=mor.POD(tolerance=1e-4), hyper_reduction=mor.ConstantStiffness())
