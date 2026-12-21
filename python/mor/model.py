"""
Reduced model: the result of the training.

It has three independent parts, each with several possible implementations:
 - the space: how the positions of the nodes are computed from a few reduced coordinates,
 - the hyper-reduction (optional): how the forces are approximated, to avoid computing all the elements,
 - the contact reduction (optional): how the contact forces are approximated, to solve fewer constraints.

This file defines what is expected from these parts. The implementations are in the folder `methods`.
"""
import json
import os
import zipfile
from abc import ABC, abstractmethod

import numpy as np

#: Description of the model: types of the parts, and their options
DESCRIPTION_FILE = "model.json"
#: All the arrays of the model, under the name of their part: "space/modes", "hyper_reduction/stiffness"...
ARRAYS_FILE = "model.npz"
FORMAT_VERSION = 1


class ReductionError(RuntimeError):
    """The scene cannot be reduced. The scene is not modified when this error is raised by apply."""


class _ModelPart(ABC):
    """Part of a reduced model, identified by `type_name` in the saved model"""

    type_name = None

    @abstractmethod
    def save(self):
        """
        :return: The description of this part: a dictionary written in JSON, for the small values; and a dictionary
            of NumPy arrays, for the large ones. Their names may contain "/"
        """

    @classmethod
    @abstractmethod
    def load(cls, description, arrays):
        """Create this part from the two dictionaries returned by save"""


class ReducedSpace(_ModelPart):
    """
    Relation between the reduced coordinates and the positions of the nodes.

    The rest position must correspond to null reduced coordinates. The fixed nodes must not move, whatever the
    reduced coordinates, because the fixed constraints are removed from the reduced scene.
    """

    #: True if the Jacobian does not depend on the reduced coordinates
    is_linear = False

    @property
    @abstractmethod
    def nb_nodes(self):
        pass

    @property
    @abstractmethod
    def nb_coordinates(self):
        """Number of reduced coordinates"""

    @abstractmethod
    def jacobian(self, coordinates):
        """Derivatives of the positions: 3 rows per node, one column per reduced coordinate"""

    @abstractmethod
    def add_mapping(self, node, reduced_state, state):
        """Add in the node the mapping from the reduced coordinates to the positions of the nodes"""

    def check(self, node):
        """Raise a ReductionError if the space cannot be applied on the node. The node must not be modified"""


class HyperReduction(_ModelPart):
    """Approximation of the forces"""

    @abstractmethod
    def check(self, node):
        """Raise a ReductionError if it cannot be applied on the node. The node must not be modified"""

    @abstractmethod
    def apply(self, node, reduced_node):
        """
        Modify the scene, once the node is mapped.

        :param node: Node containing the force fields
        :param reduced_node: Parent of the node, containing the reduced coordinates and the solver
        """


class ContactReduction(_ModelPart):
    """Approximation of the contact forces between the object and the others"""

    @abstractmethod
    def check(self, node):
        """Raise a ReductionError if it cannot be applied on the node. The node must not be modified"""

    @abstractmethod
    def apply(self, node, reduced_node):
        """Modify the scene, once the node is mapped. See HyperReduction.apply"""

    def find_problem(self, node):
        """Called once the scene is initialized. Return an error message if the node is not the expected one, or None"""
        return None

    def find_warning(self, node):
        """Called once the scene is initialized. Return a message if the approximation is not used everywhere, or None"""
        return None


class ReducedModel:
    """On disk, it is a directory containing model.json and model.npz"""

    def __init__(self, space, hyper_reduction=None, contact_reduction=None):
        self.space = space
        self.hyper_reduction = hyper_reduction
        self.contact_reduction = contact_reduction

    def save(self, directory):
        os.makedirs(directory, exist_ok=True)
        description = {"version": FORMAT_VERSION}
        arrays = {}
        for family, part in (("space", self.space), ("hyper_reduction", self.hyper_reduction),
                             ("contact_reduction", self.contact_reduction)):
            if part is None:
                description[family] = None
                continue
            part_description, part_arrays = part.save()
            description[family] = {"type": part.type_name, **part_description}
            arrays.update({f"{family}/{name}": array for name, array in part_arrays.items()})
        save_arrays(os.path.join(directory, ARRAYS_FILE), arrays)
        with open(os.path.join(directory, DESCRIPTION_FILE), "w") as file:
            json.dump(description, file, indent=1)

    @classmethod
    def load(cls, directory):
        with open(os.path.join(directory, DESCRIPTION_FILE)) as file:
            description = json.load(file)
        if description.get("version") != FORMAT_VERSION:
            raise ValueError(f"{directory}: version {description.get('version')} of the format is not supported, "
                             f"only version {FORMAT_VERSION}: train the model again")
        arrays = load_arrays(os.path.join(directory, ARRAYS_FILE))

        def load_part(base_class, family):
            # The contact reduction is missing in the older files
            part = description.get(family)
            if part is None:
                return None
            part = dict(part)
            prefix = f"{family}/"
            part_arrays = {name[len(prefix):]: array for name, array in arrays.items() if name.startswith(prefix)}
            return _find_type(base_class, part.pop("type")).load(part, part_arrays)

        return cls(load_part(ReducedSpace, "space"), load_part(HyperReduction, "hyper_reduction"),
                   load_part(ContactReduction, "contact_reduction"))


def save_arrays(path, arrays):
    """
    Compressed .npz file. The result depends only on the arrays (no date in the archive): training again gives the
    same file
    """
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, array in arrays.items():
            info = zipfile.ZipInfo(f"{name}.npy", date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            with archive.open(info, "w", force_zip64=True) as file:
                np.lib.format.write_array(file, np.asarray(array), allow_pickle=False)


def load_arrays(path):
    """Dictionary of the arrays of a .npz file"""
    with np.load(path, allow_pickle=False) as file:
        return {name: file[name] for name in file.files}


def _find_type(family, type_name):
    types = {}
    remaining = family.__subclasses__()
    while remaining:
        current = remaining.pop()
        remaining += current.__subclasses__()
        types[current.type_name] = current
    if type_name not in types:
        raise ValueError(f"Unknown {family.__name__} '{type_name}'. The known types are {sorted(types)}. "
                         "If it is defined in another module, this module must be imported first")
    return types[type_name]
