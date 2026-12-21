"""Proper orthogonal decomposition: the displacements are linear combinations of a few deformation modes"""
import hashlib
import os
import tempfile
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from ..model import ReducedSpace
from ..training import SpaceTraining


class LinearSpace(ReducedSpace):
    """Linear combinations of deformation modes, whatever the method used to compute them"""

    type_name = "linear"
    is_linear = True

    def __init__(self, modes):
        """
        :param modes: One column per mode, 3 rows per node
        """
        self.modes = np.asarray(modes, dtype=float)
        if self.modes.ndim != 2 or self.modes.shape[1] == 0 or self.modes.shape[0] % 3 != 0:
            raise ValueError("The modes must be a matrix with 3 rows per node and one column per mode, "
                             f"but its shape is {self.modes.shape}")
        if not np.all(np.isfinite(self.modes)):
            raise ValueError("The modes contain invalid numbers")

    @property
    def nb_nodes(self):
        return self.modes.shape[0] // 3

    @property
    def nb_coordinates(self):
        return self.modes.shape[1]

    def jacobian(self, coordinates):
        return self.modes

    def add_mapping(self, node, reduced_state, state):
        node.addObject("ModelOrderReductionMapping", name="reduction_mapping", input=reduced_state.getLinkPath(),
                       output=state.getLinkPath(), modesPath=_write_for_mapping(self.modes))

    def save(self):
        return {}, {"modes": self.modes}

    @classmethod
    def load(cls, description, arrays):
        return cls(arrays["modes"])


DEFAULT_TOLERANCE = 1e-3


@dataclass(frozen=True)
class POD(SpaceTraining):
    """The number of modes is determined either by `tolerance`, or by `nb_modes`"""

    #: Relative error allowed on the recorded displacements. DEFAULT_TOLERANCE if nb_modes is not given either
    tolerance: float = None

    #: Number of deformation modes. The translation modes are added to them
    nb_modes: int = None

    #: Axes along which the object can move freely, e.g. "xyz" for a walking robot, or "" if it is attached.
    #: One translation mode is added for each of them, so that the object can go further than in the records. The
    #: tolerance is then relative to the displacements without these translations
    translations: str = ""

    def __post_init__(self):
        if not set(self.translations) <= set("xyz") or len(set(self.translations)) != len(self.translations):
            raise ValueError(f"translations must contain some of the letters x, y and z, not '{self.translations}'")
        if self.tolerance is not None and self.nb_modes is not None:
            raise ValueError("Choose either the tolerance or the number of modes, not both")
        if self.nb_modes is not None and self.nb_modes < 1:
            raise ValueError("nb_modes must be at least 1")

    def fit(self, displacements):
        if not self.translations:
            return LinearSpace(self._compute_modes(displacements))

        translations = translation_modes(len(displacements) // 3, self.translations)
        deformations = displacements - translations @ (translations.T @ displacements)
        if np.linalg.norm(deformations) <= 1e-10 * np.linalg.norm(displacements):
            return LinearSpace(translations)
        return LinearSpace(np.hstack([translations, self._compute_modes(deformations)]))

    def _compute_modes(self, displacements):
        tolerance = DEFAULT_TOLERANCE if self.tolerance is None else self.tolerance
        return compute_modes(displacements, tolerance, self.nb_modes)


def translation_modes(nb_nodes, axes):
    """One normalized mode for each axis"""
    directions = np.eye(3)[:, ["xyz".index(axis) for axis in axes]]
    return np.tile(directions, (nb_nodes, 1)) / np.sqrt(nb_nodes)


def compute_modes(displacements, tolerance=DEFAULT_TOLERANCE, nb_modes=None):
    """
    :param displacements: One displacement field per column
    :param tolerance: Relative error (Frobenius norm) allowed on the displacements projected on the modes
    :param nb_modes: Number of modes, whatever the tolerance. None: as few as the tolerance allows
    :return: The modes, orthonormal, one per column
    """
    if not np.any(displacements):
        raise ValueError("There is no displacement in the records")
    modes, singular_values, _ = np.linalg.svd(displacements, full_matrices=False)
    energy = singular_values**2
    # lost[i]: relative error when only the i first modes are kept
    lost = np.sqrt(np.append(np.cumsum(energy[::-1])[::-1], 0) / np.sum(energy))
    if nb_modes is None:
        nb_modes = max(1, int(np.argmax(lost <= tolerance)))
    else:
        available = np.count_nonzero(singular_values > 1e-12 * singular_values[0])
        if nb_modes > available:
            raise ValueError(f"{nb_modes} modes are requested, but the recorded displacements only contain {available}: "
                             "record more of them, with other excitations or a smaller sampling_period")
    print(f"[mor] {nb_modes} deformation modes: the relative error on the displacements is {lost[nb_modes]:.1e}",
          flush=True)
    modes = modes[:, :nb_modes]
    # The modes are combinations of the displacements: the degrees of freedom which never move (fixed points) must not
    # move in any mode. The SVD leaves rounding errors there, large in the modes of the smallest singular values
    modes[~np.any(displacements, axis=1)] = 0
    return modes


@lru_cache(maxsize=None)
def _create_temporary_directory():
    return tempfile.TemporaryDirectory(prefix="mor_", ignore_cleanup_errors=True)


def temporary_directory():
    """For the files read by the components of SOFA. Deleted at the end of the process"""
    return _create_temporary_directory().name


def _write_for_mapping(modes):
    """ModelOrderReductionMapping only reads text files"""
    name = hashlib.sha256(modes.tobytes()).hexdigest()[:16]
    path = os.path.join(temporary_directory(), f"{name}_{modes.shape[1]}.txt")
    if not os.path.isfile(path):
        np.savetxt(path, modes, fmt="%.17g", comments="", header=f"{modes.shape[0]} {modes.shape[1]}")
    return path.replace("\\", "/")


def read_matrix(path):
    """Text file, with the number of rows and columns in the first line"""
    with open(path) as file:
        shape = tuple(int(size) for size in file.readline().split())
        matrix = np.loadtxt(file, ndmin=2)
    if matrix.shape != shape:
        raise ValueError(f"{path}: the size of the matrix is {matrix.shape}, but the header says {shape}")
    return matrix
