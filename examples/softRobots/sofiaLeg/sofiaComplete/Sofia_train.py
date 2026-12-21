"""
Compute the reduced model used by Sofia_reduced.py. Run with: python Sofia_train.py

The model of ../SofiaLeg_train.py is not enough: that leg does not touch the floor, so it does not learn how the foot
bends under the weight of the robot. Here, one of the legs is trained in the walking robot. All of them use its model.
"""
import functools
import os

import Sofia
import mor


def walk(node, time, sides):
    """The actuators are moved by the scene: only choose the direction"""
    node.getRoot().walk_controller.sides = sides


# One simulation for each direction: forward, backward, left and right
excitation = [functools.partial(walk, sides=sides) for sides in Sofia.directions.values()]
# The leg starts after 0.8 s, then does more than one turn
nb_steps = 400

if __name__ == "__main__":
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), "Sofia_leg_model")
    mor.train(Sofia.createScene, "sofia/leg0", output, excitation=excitation, nb_steps=nb_steps, sampling_period=4,
              space=mor.POD(tolerance=1e-3), hyper_reduction=mor.ElementSampling(tolerance=1e-2),
              nb_processes=len(excitation))
