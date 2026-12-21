"""
Contact modes: the contact forces on the surface of the object are nonnegative combinations of a few modes.

There is one constraint per mode, instead of one per contact point. The modes are computed with a nonnegative matrix
factorization: as the modes and their coefficients are nonnegative, the contacts only push.
"""
import hashlib
import os
import re
from dataclasses import dataclass

import numpy as np
import SofaRuntime

from ..model import ContactReduction, ReductionError
from ..training import ContactReductionTraining
from .pod import temporary_directory

# Response of SOFA in the original scene, and its version with contact modes
CONTACT_RESPONSE = "FrictionContactConstraint"
REDUCED_RESPONSE = "MORFrictionContact"

POINT_MODEL = "PointCollisionModel"


class ContactModes(ContactReduction):
    """One unilateral constraint per mode, with or without friction, whatever the method used to compute the modes"""

    type_name = "contact_modes"

    def __init__(self, modes):
        """
        :param modes: Normal forces: one column per mode, one row per point of the collision model. Not negative
        """
        self.modes = np.asarray(modes, dtype=float)
        if self.modes.ndim != 2 or self.modes.shape[1] == 0:
            raise ValueError("The contact modes must be a matrix with one row per collision point and one column per "
                             f"mode, but its shape is {self.modes.shape}")
        if not np.all(np.isfinite(self.modes)) or self.modes.min() < 0:
            raise ValueError("The contact modes must be nonnegative numbers")

    def save(self):
        return {}, {"modes": self.modes}

    @classmethod
    def load(cls, description, arrays):
        return cls(arrays["modes"])

    def check(self, node):
        _Contacts(node)

    def find_problem(self, node):
        nb_points = len(_Contacts(node).state.position.value)
        if nb_points != len(self.modes):
            return (f"The contact modes have been computed for {len(self.modes)} collision points, "
                    f"but there are {nb_points} of them")
        return None

    def find_warning(self, node):
        """
        If two collision models ask for different responses, SOFA uses neither of them, but the one of the scene: the
        contact modes are then ignored.
        """
        model = _Contacts(node).model
        others = [other for other in _collision_models(node.getRoot())
                  if other.getPathName() != model.getPathName() and other.contactResponse.value
                  # The contacts between two objects with contact modes are never reduced: this is documented
                  and not other.contactResponse.value.startswith(REDUCED_RESPONSE)
                  and _can_collide(model, other)]
        if not others:
            return None
        names = ", ".join(f"{other.getPathName()} ({other.contactResponse.value})" for other in others)
        return (f"The contacts of {model.getPathName()} are not reduced with the collision models which have their own "
                f"contactResponse: {names}. The response of the component CollisionResponse is used instead. To reduce "
                "these contacts, remove contactResponse from these collision models")

    def apply(self, node, reduced_node):
        contacts = _Contacts(node)
        separator = "&" if "?" in contacts.response else "?"
        modes_path, rows_path = self._write(contacts.friction)
        # The response is chosen by the collision model: the contacts between the other objects are not modified
        contacts.model.contactResponse.value = (
            contacts.response.replace(CONTACT_RESPONSE, REDUCED_RESPONSE, 1)
            + f"{separator}lambdaModesPath={modes_path}&lambdaModesCoeffsPath={rows_path}")

    def _write(self, friction):
        """Text files: the coefficients of the points which have some, then the row of each point in the first file"""
        used = np.flatnonzero(self.modes.any(axis=1))
        rows = np.full(len(self.modes), -1)
        rows[used] = np.arange(len(used))
        if friction:
            # The normal and the tangential forces have the same modes: if the forces of a mode are in the friction cone,
            # so are the forces of each point
            rows = np.repeat(rows, 3)

        name = f"contacts_{hashlib.sha256(self.modes.tobytes()).hexdigest()[:16]}_{self.modes.shape[1]}"
        paths = []
        for suffix, matrix, number_format in (("modes", self.modes[used], "%.17g"),
                                              (f"rows{len(rows)}", rows[:, None], "%d")):
            path = os.path.join(temporary_directory(), f"{name}_{suffix}.txt").replace("\\", "/")
            if not os.path.isfile(path):
                np.savetxt(path, matrix, fmt=number_format, comments="", header=f"{matrix.shape[0]} {matrix.shape[1]}")
            paths.append(path)
        return paths


DEFAULT_TOLERANCE = 0.1


@dataclass(frozen=True)
class NonnegativeFactorization(ContactReductionTraining):
    """
    The number of modes is determined either by `tolerance`, or by `nb_modes`.

    A point without any contact force in the simulations never has one in the reduced scene: it may go through the other
    objects. The simulations must cover all the zones of contact.
    """

    #: Relative error allowed on the recorded contact forces. DEFAULT_TOLERANCE if nb_modes is not given either
    tolerance: float = None

    #: Number of contact modes
    nb_modes: int = None

    def __post_init__(self):
        if self.tolerance is not None and self.nb_modes is not None:
            raise ValueError("Choose either the tolerance or the number of modes, not both")
        if self.nb_modes is not None and self.nb_modes < 1:
            raise ValueError("nb_modes must be at least 1")

    def check(self, node):
        _Contacts(node)
        _find_constraint_solver(node)

    def prepare(self, node):
        _find_constraint_solver(node).computeConstraintForces.value = True

    def record(self, node):
        contacts = _Contacts(node)
        forces = np.asarray(_find_constraint_solver(node).constraintForces.value, dtype=float).ravel()
        return {"forces": normal_forces(contacts.state.constraint.value, forces, len(contacts.state.position.value),
                                        contacts.friction)}

    def compress(self, records):
        """The records without contact are useless"""
        forces = records["forces"]
        return {"forces": forces[forces.any(axis=1)]}

    def fit(self, records):
        forces = records["forces"].T
        if not forces.any():
            raise ValueError("There is no contact force in the records")
        # Only the distribution of the forces matters, not their intensity: an impact has the same weight as a slow contact
        norms = np.linalg.norm(forces, axis=0)
        forces = forces[:, norms > 1e-6 * norms.max()]
        forces = forces / np.linalg.norm(forces, axis=0)

        used = forces.any(axis=1)
        tolerance = DEFAULT_TOLERANCE if self.tolerance is None else self.tolerance
        used_modes, error = compute_contact_modes(forces[used], tolerance, self.nb_modes)
        print(f"[mor] {used_modes.shape[1]} contact modes, on {np.count_nonzero(used)} points: the relative error on the "
              f"contact forces is {error:.1e}", flush=True)
        modes = np.zeros((len(forces), used_modes.shape[1]))
        modes[used] = used_modes
        return ContactModes(modes)


def normal_forces(constraint_matrix, constraint_forces, nb_points, friction):
    """
    Normal contact force on each point of the collision model.

    :param constraint_matrix: Constraints on the collision points: a sparse matrix, 3 columns per point
    :param constraint_forces: Forces of all the constraints of the scene
    :param friction: True if a contact is made of 3 consecutive constraints: the normal one, and 2 tangential ones
    """
    matrix = constraint_matrix.tocsr()
    # The other rows are the constraints which are not on this object
    rows = np.flatnonzero(np.diff(matrix.indptr))
    forces = np.zeros(nb_points)
    if len(rows) == 0 or len(constraint_forces) == 0:
        return forces
    if friction:
        if len(rows) % 3 != 0:
            raise ReductionError("There are other constraints than the contacts on the collision model")
        rows = rows[::3]
    # A contact acts on a single point, along a unit vector
    contacts = matrix[rows].tocoo()
    points = np.zeros(len(rows), dtype=int)
    points[contacts.row] = contacts.col // 3
    np.add.at(forces, points, constraint_forces[rows])
    return np.maximum(forces, 0)


def compute_contact_modes(forces, tolerance=DEFAULT_TOLERANCE, nb_modes=None):
    """
    :param forces: Nonnegative matrix, one distribution of forces per column
    :param tolerance: Relative error (Frobenius norm) allowed on the forces
    :param nb_modes: Number of modes, whatever the tolerance. None: as few as the tolerance allows
    :return: The modes, normalized, one per column, and the relative error
    """
    norm = np.linalg.norm(forces)
    largest = min(forces.shape)
    if nb_modes is None:
        # No factorization is better than the singular value decomposition with the same number of modes
        energy = np.linalg.svd(forces, compute_uv=False)**2
        lost = np.sqrt(np.append(np.cumsum(energy[::-1])[::-1], 0) / np.sum(energy))
        candidates = range(max(1, int(np.argmax(lost <= tolerance))), largest + 1)
    else:
        if nb_modes > largest:
            raise ValueError(f"{nb_modes} contact modes are requested, but the records can only give {largest}: "
                             "record more of them, with other excitations or a smaller sampling_period")
        candidates = [nb_modes]

    for count in candidates:
        modes, coefficients = factorize(forces, count)
        error = np.linalg.norm(forces - modes @ coefficients) / norm
        if error <= tolerance:
            break
    else:
        if nb_modes is None:
            # The recorded distributions themselves are modes, without any error
            modes, error = forces, 0.0
    modes = modes[:, modes.any(axis=0)]
    modes = modes / np.linalg.norm(modes, axis=0)
    # The iterations make some coefficients tend to 0 without reaching it. If a mode had only such coefficients on the
    # current contacts, its constraint would be singular
    modes[modes < 1e-4] = 0
    return modes, error


def factorize(matrix, rank, max_iterations=1000, tolerance=1e-5):
    """
    Nonnegative matrix factorization: matrix ~ modes @ coefficients. Nothing is random: the result is always the same.

    Hierarchical alternating least squares, starting from the singular value decomposition.
    """
    modes = _initial_modes(matrix, rank)
    coefficients = np.maximum(np.linalg.lstsq(modes, matrix, rcond=None)[0], 0)
    norm = np.linalg.norm(matrix)
    previous_error = np.inf
    for iteration in range(max_iterations):
        _update_rows(coefficients, modes.T @ matrix, modes.T @ modes)
        # A view: the modes are modified
        _update_rows(modes.T, coefficients @ matrix.T, coefficients @ coefficients.T)
        if iteration % 10 == 9:
            error = np.linalg.norm(matrix - modes @ coefficients) / norm
            if error >= (1 - tolerance) * previous_error:
                break
            previous_error = error
    return modes, coefficients


def _update_rows(rows, product, gram):
    """Best nonnegative value of each row in turn, the others being fixed"""
    for k in range(len(rows)):
        if gram[k, k] > 0:
            rows[k] = np.maximum(rows[k] + (product[k] - gram[k] @ rows) / gram[k, k], 0)


def _initial_modes(matrix, count):
    """
    Nonnegative parts of the singular vectors (NNDSVD, Boutsidis and Gallopoulos 2008).

    They are slightly increased everywhere: a null coefficient could remain null in all the iterations.
    """
    left, _, right = np.linalg.svd(matrix, full_matrices=False)
    modes = np.empty((len(matrix), count))
    for k in range(count):
        # The sign of the singular vectors is arbitrary: keep the one with the largest nonnegative parts
        sizes = [np.linalg.norm(np.maximum(sign * left[:, k], 0)) * np.linalg.norm(np.maximum(sign * right[k], 0))
                 for sign in (1, -1)]
        modes[:, k] = np.maximum(left[:, k] if sizes[0] >= sizes[1] else -left[:, k], 0)
    return modes + 0.01 * modes.max()


class _Contacts:
    """Collision model of a node, and the response to its contacts"""

    def __init__(self, node):
        path = node.getPathName()
        models = _collision_models(node)
        if len(models) != 1 or models[0].getClassName() != POINT_MODEL:
            names = ", ".join(model.getClassName() for model in models) or "none"
            raise ReductionError(f"The reduction of the contacts requires exactly one collision model under {path}, "
                                 f"a {POINT_MODEL}: found {names}")
        self.model = models[0]
        if self.model.selfCollision.value:
            raise ReductionError(f"The self-collisions of {self.model.getPathName()} cannot be reduced")
        self.state = self.model.getContext().getMechanicalState()
        if self.state is None:
            raise ReductionError(f"There is no mechanical state with {self.model.getPathName()}")

        self.response = self.model.contactResponse.value or _scene_response(node)
        name, *parameters = re.split("[?&]", self.response)
        if name not in (CONTACT_RESPONSE, REDUCED_RESPONSE):
            raise ReductionError(f"The reduction of the contacts requires the response {CONTACT_RESPONSE}, not {name}")
        values = dict(parameter.split("=", 1) for parameter in parameters if "=" in parameter)
        # 0.8 is the default value of SOFA
        self.friction = float(values.get("mu", 0.8)) > 0


def _collision_models(node):
    return [component for component in _components(node)
            if "CollisionModel" in SofaRuntime.getCategories(component.getClassName())
            # Created by SOFA during the initialization
            and component.getClassName() != "CubeCollisionModel"]


def _can_collide(model, other):
    """Two collision models do not collide if they have a common group"""
    groups, other_groups = (set(m.group.getValueString().split()) for m in (model, other))
    return groups.isdisjoint(other_groups)


def _scene_response(node):
    for component in _components(node.getRoot()):
        if component.getClassName() == "CollisionResponse":
            response = component.findData("response").getValueString().strip()
            parameters = component.responseParams.value.strip()
            return f"{response}?{parameters}" if parameters else response
    raise ReductionError("The reduction of the contacts requires a CollisionResponse in the scene")


def _find_constraint_solver(node):
    for component in _components(node.getRoot()):
        if component.findData("computeConstraintForces") is not None:
            return component
    raise ReductionError("The reduction of the contacts requires a constraint solver able to compute the forces, "
                         "such as BlockGaussSeidelConstraintSolver")


def _components(node):
    yield from node.objects
    for child in node.children:
        yield from _components(child)
