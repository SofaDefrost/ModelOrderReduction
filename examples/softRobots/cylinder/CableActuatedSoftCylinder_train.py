"""
Compute the reduced model used by CableActuatedSoftCylinder_reduced.py. Run with: python CableActuatedSoftCylinder_train.py

The effector follows a spiral covering the workspace, rather than the particular trajectory of the original scene.
"""
import os

import numpy as np

import CableActuatedSoftCylinder
import mor

time_step = 0.01
nb_steps = 1200


def create_training_scene(root):
    CableActuatedSoftCylinder.createScene(root)
    # The target is moved by the excitation instead
    for component in list(root.target.objects):
        if isinstance(component, CableActuatedSoftCylinder.TargetController):
            root.target.removeObject(component)


def move_target(node, time):
    progress = time / (nb_steps * time_step)
    angle = np.pi * time
    ramp = min(3 * progress, 1.0)
    x, y = 0.25 * progress * np.cos(angle), 0.25 * progress * np.sin(angle)
    radius = CableActuatedSoftCylinder.cylinder_height * (1 - 0.05 * ramp)
    position = radius * np.array([x, y, np.sqrt(1 - x**2 - y**2)])
    node.getRoot().target.target_state.position.value = [position.tolist()]


if __name__ == "__main__":
    output = os.path.join(os.path.dirname(os.path.abspath(__file__)), "CableActuatedSoftCylinder_model")
    mor.train(create_training_scene, "physics", output, excitation=move_target, nb_steps=nb_steps)
