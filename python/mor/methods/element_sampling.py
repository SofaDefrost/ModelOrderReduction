"""
Element sampling: only a few elements are computed, and their forces are weighted to represent all the others.

The force fields of SOFA which cannot select their elements are replaced by their version of ModelOrderReduction (LEGACY).

The weights are computed with the method ECSW (energy-conserving sampling and weighting, Farhat et al. 2014).
"""
from dataclasses import dataclass

import numpy as np
import SofaRuntime

from ..model import HyperReduction, ReductionError
from ..training import HyperReductionTraining


@dataclass(frozen=True)
class _Legacy:
    """A force field of SOFA which cannot select its elements, replaced by its version in ModelOrderReduction"""

    replacement: str
    nodes_per_element: int
    #: Values of the Data 'method' supported by the replacement. None: no such Data
    methods: tuple = None


LEGACY = {
    "TetrahedronFEMForceField": _Legacy("HyperReducedTetrahedronFEMForceField", 4, ("large",)),
    "TetrahedralCorotationalFEMForceField": _Legacy("HyperReducedTetrahedralCorotationalFEMForceField", 4, ("large",)),
    "HexahedronFEMForceField": _Legacy("HyperReducedHexahedronFEMForceField", 8, ("large",)),
    "TriangleFEMForceField": _Legacy("HyperReducedTriangleFEMForceField", 3, ("large",)),
    "TetrahedronHyperelasticityFEMForceField": _Legacy("HyperReducedTetrahedronHyperelasticityFEMForceField", 4),
    "RestShapeSpringsForceField": _Legacy("HyperReducedRestShapeSpringsForceField", 1),
}
HYPER_REDUCED = {legacy.replacement: legacy for legacy in LEGACY.values()}

# Below this fraction of the largest recorded forces, the forces of a force field are only rounding errors
_NEGLIGIBLE_FORCE = 1e-12

# Links of every object, which are not parameters
_NOT_PARAMETERS = ("name", "context", "slaves", "master")

# Data of the topology containing the elements
TOPOLOGY_DATA = {
    "Edge": "edges", "Triangle": "triangles", "Quad": "quads",
    "Tetrahedron": "tetrahedra", "Hexahedron": "hexahedra", "Prism": "prisms", "Pyramid": "pyramids",
}


@dataclass
class ElementSelection:
    """The elements of a force field kept in the reduced model, and their weights"""

    indices: np.ndarray
    weights: np.ndarray

    #: Name of the force field. None: the only force field supporting a selection of elements
    force_field: str = None

    def __post_init__(self):
        self.indices = np.asarray(self.indices, dtype=int).ravel()
        self.weights = np.asarray(self.weights, dtype=float).ravel()
        if len(self.indices) == 0:
            raise ValueError("The selection of elements is empty")
        if len(self.indices) != len(self.weights):
            raise ValueError(f"{len(self.indices)} elements are selected, but there are {len(self.weights)} weights")
        if self.indices.min() < 0 or len(np.unique(self.indices)) != len(self.indices):
            raise ValueError("The indices of the selected elements must be positive and unique")
        if not np.all(np.isfinite(self.weights)) or self.weights.min() < 0:
            raise ValueError("The weights of the elements must be positive")


class WeightedElements(HyperReduction):
    """Selections of elements, one per force field, whatever the method used to compute them"""

    type_name = "weighted_elements"

    def __init__(self, selections):
        self.selections = list(selections)

    def check(self, node):
        _match_selections(node, self.selections)

    def apply(self, node, reduced_node):
        for force_field, selection in _match_selections(node, self.selections):
            force_field = _selectable_version(force_field)
            force_field.elementIndices.value = selection.indices.tolist()
            force_field.elementWeights.value = selection.weights.tolist()

    def save(self):
        """The selections are numbered in the arrays: the names of the force fields may be any text"""
        arrays = {}
        for i, selection in enumerate(self.selections):
            arrays[f"selections/{i}/indices"] = selection.indices
            arrays[f"selections/{i}/weights"] = selection.weights
        return {"force_fields": [selection.force_field for selection in self.selections]}, arrays

    @classmethod
    def load(cls, description, arrays):
        return cls(ElementSelection(arrays[f"selections/{i}/indices"], arrays[f"selections/{i}/weights"], name)
                   for i, name in enumerate(description["force_fields"]))


@dataclass(frozen=True)
class ElementSampling(HyperReductionTraining):
    #: Relative error allowed on the recorded reduced forces. It determines the number of elements
    tolerance: float = 1e-2

    def check(self, node):
        force_fields = _selectable_force_fields(node)
        _check_not_already_selected(force_fields)
        if len({f.name.value for f in force_fields}) != len(force_fields):
            raise ReductionError(f"{node.getPathName()}: the force fields must have different names")

    def prepare(self, node):
        for force_field in _selectable_force_fields(node):
            force_field = _selectable_version(force_field)
            if force_field.getClassName() in HYPER_REDUCED:
                force_field.recordElementForces.value = True

    def record(self, node, jacobian):
        """Contributions of the elements to the reduced forces, for each force field"""
        contributions = {}
        for force_field in _selectable_force_fields(node):
            legacy = HYPER_REDUCED.get(force_field.getClassName())
            if legacy is None:
                # In mechanics, the gradient of the energy of an element is its internal forces
                forces = np.array(force_field.elementGradients.value)
                elements = _elements(force_field)
            else:
                elements = np.array(force_field.elementNodes.value, dtype=int).reshape(-1, legacy.nodes_per_element)
                forces = np.array(force_field.elementForces.value).reshape(len(elements), -1)
            if forces.shape != (len(elements), 3 * elements.shape[1]):
                raise ReductionError(f"{force_field.getPathName()}: the size of the forces {forces.shape} does not "
                                     f"match the {len(elements)} elements of the topology")
            contributions[force_field.name.value] = project_element_forces(forces, elements, jacobian)
        return contributions

    def compress(self, records):
        """
        The selection uses the matrix C of the contributions (one column per element) only through C·1, Cᵀr, ‖Cw‖ and
        least squares on its columns: these are the same with R of the QR decomposition C = QR, as Q has orthonormal
        columns. R has at most one row per element, whatever the number of records
        """
        compressed = {}
        for name, contributions in records.items():
            matrix = contributions.reshape(-1, contributions.shape[-1])
            if matrix.shape[0] > matrix.shape[1]:
                matrix = np.linalg.qr(matrix, mode="r")
            compressed[name] = matrix
        return compressed

    def fit(self, records):
        """
        A force field without any force in the records has no selection: nothing tells which elements represent it. It is
        kept with all its elements, rather than none, as it may produce forces in other simulations than the training
        """
        records = {name: contributions.reshape(-1, contributions.shape[-1]) for name, contributions in records.items()}
        largest = max(np.linalg.norm(contributions) for contributions in records.values())
        if largest == 0:
            raise ValueError("The force fields produced no force during the training: the excitation must deform the "
                             "object. With hyper_reduction=None, the forces are not approximated")

        selections = []
        for name, contributions in records.items():
            if np.linalg.norm(contributions.sum(axis=1)) <= _NEGLIGIBLE_FORCE * largest:
                print(f"[mor] {name}: no force during the training, all its {contributions.shape[1]} elements are kept",
                      flush=True)
                continue
            indices, weights = select_elements(contributions, self.tolerance)
            print(f"[mor] {name}: {len(indices)} elements selected out of {contributions.shape[1]}", flush=True)
            selections.append(ElementSelection(indices, weights, name))
        return WeightedElements(selections)


def project_element_forces(element_forces, elements, jacobian):
    """
    Contribution of each element to the reduced forces.

    :param element_forces: Forces of each element on its nodes: (number of elements, 3 * nodes per element)
    :param elements: Indices of the nodes of each element: (number of elements, nodes per element)
    :param jacobian: Derivatives of the positions: 3 rows per node, one column per reduced coordinate
    :return: Matrix (number of reduced coordinates, number of elements)
    """
    nb_elements, nodes_per_element = elements.shape
    node_jacobians = jacobian.reshape(-1, 3, jacobian.shape[1])
    forces = element_forces.reshape(nb_elements, nodes_per_element, 3)
    contributions = np.zeros((jacobian.shape[1], nb_elements))
    for i in range(nodes_per_element):
        contributions += np.einsum("edm,ed->me", node_jacobians[elements[:, i]], forces[:, i])
    return contributions


class _SelectedColumns:
    """
    QR decomposition of the selected columns of a matrix, updated when a column is added or removed. Solving the least
    squares problem from scratch for each change of the selection would dominate the time of select_elements.
    """

    def __init__(self, matrix, target):
        self.matrix = matrix
        self.target = target
        self.indices = []
        self._q = np.zeros((matrix.shape[0], 0), order="F")
        self._r = np.zeros((0, 0))

    def add(self, index):
        """Return False, without adding the column, if it depends linearly on the selected ones"""
        size = len(self.indices)
        q = self._q[:, :size]
        column = self.matrix[:, index]
        coefficients = q.T @ column
        orthogonal = column - q @ coefficients
        # A second pass is necessary to be orthogonal up to the rounding errors
        correction = q.T @ orthogonal
        orthogonal -= q @ correction
        norm = np.linalg.norm(orthogonal)
        if norm <= 1e-12 * np.linalg.norm(column):
            return False

        if size == self._q.shape[1]:
            capacity = max(64, 2 * size)
            larger_q = np.zeros((self._q.shape[0], capacity), order="F")
            larger_q[:, :size] = q
            larger_r = np.zeros((capacity, capacity))
            larger_r[:size, :size] = self._r[:size, :size]
            self._q, self._r = larger_q, larger_r
        self._q[:, size] = orthogonal / norm
        self._r[:size, size] = coefficients + correction
        self._r[size, size] = norm
        self.indices.append(index)
        return True

    def remove(self, position):
        """Remove a column, from its position in the list of the selected columns"""
        size = len(self.indices)
        # Without this column, only the last rows of R are not triangular anymore
        rotation, triangle = np.linalg.qr(self._r[position:size, position + 1:size])
        self._r[:position, position:size - 1] = self._r[:position, position + 1:size].copy()
        self._r[position:size - 1, position:size - 1] = triangle
        self._q[:, position:size - 1] = self._q[:, position:size] @ rotation
        del self.indices[position]

    def solve(self):
        """Least squares solution, without constraint on the sign: one weight per selected column"""
        size = len(self.indices)
        return np.linalg.solve(self._r[:size, :size], self._q[:, :size].T @ self.target)

    def residual(self, weights):
        size = len(self.indices)
        return self.target - self._q[:, :size] @ (self._r[:size, :size] @ weights)


def select_elements(contributions, tolerance):
    """
    Energy-conserving sampling and weighting (ECSW, Farhat et al. 2014): find a few positive weights such that the
    weighted sum of the contributions approximates their sum. It is a sparse non-negative least squares problem.

    :param contributions: One column per element
    :param tolerance: Relative error allowed on the sum
    :return: The indices of the selected elements (sorted), and their weights
    """
    target = contributions.sum(axis=1)
    target_norm = np.linalg.norm(target)
    if target_norm == 0:
        raise ValueError("The sum of the contributions of the elements is null")

    selected = _SelectedColumns(contributions, target)
    weights = np.zeros(0)  # In the order of selected.indices
    residual = target
    for _ in range(3 * contributions.shape[1]):
        if np.linalg.norm(residual) <= tolerance * target_norm:
            order = np.argsort(selected.indices)
            return np.array(selected.indices, dtype=int)[order], weights[order]

        correlation = contributions.T @ residual
        correlation[selected.indices] = -np.inf
        best = int(np.argmax(correlation))
        if correlation[best] <= 0 or not selected.add(best):
            break
        weights = np.append(weights, 0.)

        while True:
            candidate = selected.solve()
            negative = candidate <= 0
            if not negative.any():
                break
            # Go towards the candidate until a weight vanishes, and remove this element
            steps = np.full(len(weights), np.inf)
            steps[negative] = weights[negative] / (weights[negative] - candidate[negative])
            first = np.argmin(steps)
            weights = weights + steps[first] * (candidate - weights)
            weights[first] = 0
            for position in np.flatnonzero(weights <= 0)[::-1]:
                selected.remove(position)
            weights = weights[weights > 0]
        weights = candidate
        residual = selected.residual(weights)

    raise ValueError(f"No selection of elements reaches the tolerance {tolerance}: "
                     f"the error is {np.linalg.norm(residual) / target_norm:.2e}")


def _force_fields(node):
    """Force fields acting on the mechanical state of the node: in the node, or in child nodes without a state"""
    force_fields = [c for c in node.objects if "ForceField" in SofaRuntime.getCategories(c.getClassName())]
    for child in node.children:
        if not any("MechanicalState" in SofaRuntime.getCategories(c.getClassName()) for c in child.objects):
            force_fields += _force_fields(child)
    return force_fields


def _support(force_field):
    """None if the force field can select its elements (possibly after its replacement), else the reason why not"""
    class_name = force_field.getClassName()
    if force_field.findData("elementGradients") is not None:
        return None
    legacy = LEGACY.get(class_name) or HYPER_REDUCED.get(class_name)
    if legacy is None:
        return f"{class_name} cannot select its elements"
    if force_field.getTemplateName() not in ("Vec3d", "Vec3"):
        return f"{class_name} can select its elements only with the template Vec3"
    if legacy.methods is not None and force_field.method.value not in legacy.methods:
        return (f"{class_name} can select its elements only with the method " + " or ".join(legacy.methods) +
                f", not '{force_field.method.value}'")
    if force_field.findData("assembling") is not None and force_field.assembling.value:
        return f"{class_name} cannot select its elements with assembling=True"
    directions = force_field.findData("activeDirections")
    if directions is not None and directions.isSet() and not all(directions.value):
        return f"{class_name} cannot select its elements with activeDirections"
    return None


def _selectable_version(force_field):
    """The force field itself, or its version of ModelOrderReduction replacing it in the scene, with the same name"""
    legacy = LEGACY.get(force_field.getClassName())
    if legacy is None:
        return force_field

    parameters = {}
    for data in force_field.getDataFields():
        if data.getName() in _NOT_PARAMETERS:
            continue
        if data.hasParent():
            parameters[data.getName()] = data.getParent().getLinkPath()
        elif data.isSet():
            parameters[data.getName()] = _value(data)
    for link in force_field.getLinks():
        path = link.getLinkedPath()
        if link.getName() not in _NOT_PARAMETERS and path:
            parameters[link.getName()] = path

    # The scene does not necessarily load this plugin
    SofaRuntime.importPlugin("ModelOrderReduction")
    node = force_field.getContext()
    name = force_field.name.value
    template = force_field.getTemplateName()
    node.removeObject(force_field)
    print(f"[mor] {node.getPathName()}/{name}: {force_field.getClassName()} replaced by {legacy.replacement}, "
          "able to select its elements", flush=True)
    return node.addObject(legacy.replacement, name=name, template=template, **parameters)


def _value(data):
    """Value of a Data, without the loss of precision of its text"""
    try:
        value = data.value
    except Exception:
        return data.getValueString()
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, (bool, int, float, str)) or (isinstance(value, list) and
                                                      all(isinstance(v, (bool, int, float, str)) for v in value)):
        return value
    return data.getValueString()


def _selectable_force_fields(node):
    """Force fields able to provide the forces of their elements, and to select them"""
    force_fields = _force_fields(node)
    selectable = [f for f in force_fields if _support(f) is None]
    if not selectable:
        reasons = "".join(f"{_support(f)}. " for f in force_fields)
        raise ReductionError(f"{node.getPathName()}: no force field is able to select its elements. {reasons}"
                             "With hyper_reduction=False, the forces are not approximated")
    return selectable


def _elements(force_field):
    element_type = force_field.getTemplateName().split(",")[-1]
    if element_type not in TOPOLOGY_DATA:
        raise ReductionError(f"{force_field.getPathName()}: the elements '{element_type}' are not supported")
    topology = force_field.findLink("topology").getLinkedBase()
    return np.array(topology.findData(TOPOLOGY_DATA[element_type]).value, dtype=int)


def _match_selections(node, selections):
    """List of (force field, selection)"""
    force_fields = _force_fields(node)
    supported = [f for f in force_fields if _support(f) is None]
    _check_not_already_selected(supported)

    matches = []
    for selection in selections:
        candidates = [f for f in supported if selection.force_field in (None, f.name.value)]
        if len(candidates) == 1:
            matches.append((candidates[0], selection))
            continue

        target = selection.force_field or "the force field"
        message = f"{node.getPathName()}: cannot find {target} for the selection of elements of the reduced model. "
        if candidates:
            message += "Several force fields match: " + ", ".join(f.name.value for f in candidates)
        else:
            message += "No force field matches. "
            for force_field in force_fields:
                if force_field in supported:
                    message += f"There is {force_field.getClassName()}, but its name is '{force_field.name.value}'. "
                else:
                    message += f"{_support(force_field)}. "
            message += "With hyper_reduction=False, all the elements are computed"
        raise ReductionError(message)

    if len({f.name.value for f, _ in matches}) != len(matches):
        raise ReductionError(f"{node.getPathName()}: several selections of elements apply to the same force field")
    return matches


def _check_not_already_selected(force_fields):
    for force_field in force_fields:
        if force_field.findData("elementIndices") is None:
            continue
        selected = len(force_field.elementIndices.value) > 0 or len(force_field.elementWeights.value) > 0
        if force_field.findData("performECSW") is not None:
            selected = selected or force_field.performECSW.value or force_field.prepareECSW.value
        if selected:
            raise ReductionError(f"{force_field.getPathName()} already has a selection of elements: "
                                 "this is not supported by the hyper-reduction")
