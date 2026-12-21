"""
Ready-made excitations, to make the object move during the training.

They apply on a component, given by its path: from the node to reduce, e.g. "north/cable", or from the root if it
starts with "/", e.g. "/actuator/state". The path can also be the one of a node containing a cable or a pressure.
All of them can be used with several processes.
"""
import itertools
from dataclasses import dataclass

import numpy as np

from .model import ReductionError

# Components excited by default when the path is the one of a node
ACTUATORS = ("CableConstraint", "SurfacePressureConstraint")


@dataclass(frozen=True)
class Ramp:
    """Increase a value (cable displacement, pressure...) by increments, from 0 to a maximum, then hold it"""

    path: str

    #: Added at each increment, starting at the first time step. It can be negative, with a negative maximum
    increment: float
    maximum: float

    #: The object has time to move between two increments
    steps_per_increment: int = 10

    #: Name of the Data. If it is a vector, all its values are the same
    data: str = "value"

    def __post_init__(self):
        if self.increment * self.maximum <= 0:
            raise ValueError("increment and maximum must have the same sign, and not be null")
        _check_steps(self.steps_per_increment)

    @property
    def nb_steps(self):
        """Number of time steps until the end of the last increment"""
        return _nb_increments(self.maximum / self.increment) * self.steps_per_increment

    def __call__(self, node, time):
        increments = 1 + _step(node, time) // self.steps_per_increment
        value = min(increments * abs(self.increment), abs(self.maximum)) * np.sign(self.increment)
        data = _find_data(node, self.path, self.data)
        current = data.value
        data.value = float(value) if np.ndim(current) == 0 else [float(value)] * max(1, len(current))


@dataclass(frozen=True)
class Circle:
    """Translate the points of a MechanicalObject along a circle, by increments. The circle starts at their rest position"""

    path: str
    radius: float

    #: Angle of each increment, in radians
    increment: float = 0.1

    #: Total angle, in radians
    maximum: float = 2 * np.pi

    steps_per_increment: int = 10

    #: Plane of the circle: its center is at a distance `radius` from the rest position, along the second axis
    plane: str = "xy"

    def __post_init__(self):
        if self.increment <= 0 or self.maximum <= 0:
            raise ValueError("increment and maximum must be positive")
        if len(self.plane) != 2 or len(set(self.plane)) != 2 or not set(self.plane) <= set("xyz"):
            raise ValueError(f"plane must contain two of the letters x, y and z, not '{self.plane}'")
        _check_steps(self.steps_per_increment)

    @property
    def nb_steps(self):
        """Number of time steps until the end of the last increment"""
        return _nb_increments(self.maximum / self.increment) * self.steps_per_increment

    def __call__(self, node, time):
        angle = min((1 + _step(node, time) // self.steps_per_increment) * self.increment, self.maximum)
        positions = np.array(_find_data(node, self.path, "rest_position").value)
        first, second = ("xyz".index(axis) for axis in self.plane)
        positions[:, first] -= self.radius * np.sin(angle)
        positions[:, second] += self.radius * (1 - np.cos(angle))
        _find_data(node, self.path, "position").value = positions


@dataclass(frozen=True)
class Together:
    """Several excitations in the same simulation. Without any, the object moves by itself, e.g. because of gravity"""

    excitations: tuple

    def __call__(self, node, time):
        for excitation in self.excitations:
            excitation(node, time)


def all_combinations(excitations):
    """
    One simulation for each combination of the excitations, including none of them: 2^n simulations.

    :return: A list, to be used as the parameter `excitation` of the training
    """
    excitations = list(excitations)
    return [Together(combination) for size in range(len(excitations) + 1)
            for combination in itertools.combinations(excitations, size)]


def _check_steps(steps_per_increment):
    if steps_per_increment < 1:
        raise ValueError("steps_per_increment must be at least 1")


def _nb_increments(ratio):
    """Round up, except for the rounding errors"""
    return int(np.ceil(ratio - 1e-9))


def _step(node, time):
    return round(time / node.getRoot().dt.value)


def _find_data(node, path, data_name):
    names = path.strip("/").split("/")
    current = node.getRoot() if path.startswith("/") else node
    for name in names[:-1]:
        current = current and current.getChild(name)
    component = current and current.getObject(names[-1])
    child = current and current.getChild(names[-1])
    if component is None and child is not None:
        actuators = [c for c in child.objects if c.getClassName() in ACTUATORS]
        if len(actuators) != 1:
            raise ReductionError(f"The node '{path}' must contain exactly one {' or '.join(ACTUATORS)}, but it has "
                                 f"{len(actuators)}: give the path of the component")
        component = actuators[0]
    if component is None:
        raise ReductionError(f"There is no component '{path}'. The path must start from the node to reduce, or from the "
                             "root if it begins with '/'")
    data = component.findData(data_name)
    if data is None:
        raise ReductionError(f"{component.getPathName()} has no Data '{data_name}'")
    return data
