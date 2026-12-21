"""
Exact reduction of linear force fields: their reduced stiffness is computed once, and no element is computed during the
simulation.

The force fields of the node whose stiffness does not depend on the positions (finite elements with small
displacements) are replaced by a single ReducedStiffnessForceField on the reduced coordinates: f = -K q, where
K = J^T K_full J. The other force fields are kept: they are computed on all their elements. It requires a linear
reduced space, and a rest position corresponding to null reduced coordinates.
"""
from dataclasses import dataclass

import numpy as np

from ..model import HyperReduction, ReductionError
from ..training import HyperReductionTraining
from .element_sampling import _force_fields

#: Force fields with a constant stiffness, and the condition for it. TriangleFEMForceField is not linear, even with
#: method="small": its strain-displacement matrices are computed from the current positions
_LINEAR = {
    "TetrahedronFEMForceField": lambda force_field: force_field.method.value == "small",
    "HexahedronFEMForceField": lambda force_field: force_field.method.value == "small",
    "LinearSmallStrainFEMForceField": lambda force_field: True,
}


def _is_linear(force_field):
    condition = _LINEAR.get(force_field.getClassName())
    return condition is not None and condition(force_field)


def _linear_force_fields(node):
    return [force_field for force_field in _force_fields(node) if _is_linear(force_field)]


def _check_linear(node, names=None):
    force_fields = _linear_force_fields(node)
    if names is not None:
        found = {force_field.name.value for force_field in force_fields}
        missing = [name for name in names if name not in found]
        if missing:
            raise ReductionError(f"{node.getPathName()}: there is no linear force field named {', '.join(missing)}. "
                                 f"The supported ones are {_supported()}")
        force_fields = [force_field for force_field in force_fields if force_field.name.value in names]
    if not force_fields:
        raise ReductionError(f"{node.getPathName()}: no linear force field to replace. The supported ones are "
                             f"{_supported()}")
    if len({force_field.name.value for force_field in force_fields}) != len(force_fields):
        raise ReductionError(f"{node.getPathName()}: the linear force fields must have different names")
    if len({force_field.rayleighStiffness.value for force_field in force_fields}) > 1:
        raise ReductionError(f"{node.getPathName()}: the linear force fields must have the same rayleighStiffness, "
                             "as they are replaced by a single force field")
    return force_fields


def _supported():
    return ", ".join(name if name == "LinearSmallStrainFEMForceField" else f"{name} with method='small'"
                     for name in sorted(_LINEAR))


class ReducedStiffness(HyperReduction):
    """Constant reduced stiffness, replacing some linear force fields"""

    type_name = "reduced_stiffness"

    def __init__(self, force_fields, stiffness):
        #: Names of the replaced force fields
        self.force_fields = list(force_fields)
        self.stiffness = np.asarray(stiffness, dtype=float)

    def check(self, node):
        _check_linear(node, self.force_fields)

    def apply(self, node, reduced_node):
        size = reduced_node.getMechanicalState().position.value.size
        if self.stiffness.shape != (size, size):
            raise ReductionError(f"{node.getPathName()}: the reduced stiffness is {self.stiffness.shape}, but there "
                                 f"are {size} reduced coordinates")
        force_fields = _check_linear(node, self.force_fields)
        # The damping proportional to the stiffness is kept
        rayleigh_stiffness = force_fields[0].rayleighStiffness.value
        for force_field in force_fields:
            force_field.getContext().removeObject(force_field)
        reduced_node.addObject("ReducedStiffnessForceField", template="Vec1d", name="reduced_stiffness",
                               stiffness=self.stiffness.ravel().tolist(), rayleighStiffness=rayleigh_stiffness)

    def save(self):
        return {"force_fields": self.force_fields}, {"stiffness": self.stiffness}

    @classmethod
    def load(cls, description, arrays):
        return cls(description["force_fields"], arrays["stiffness"])


@dataclass(frozen=True)
class ConstantStiffness(HyperReductionTraining):
    """
    Replace the linear force fields by their reduced stiffness, computed once. Exact, as long as the force fields are
    linear: TetrahedronFEMForceField and HexahedronFEMForceField with method="small". The reduced space must be
    linear.
    """

    #: The stiffness does not depend on the motion: one time step is enough
    needs_motion = False

    def check(self, node):
        _check_linear(node)

    def record(self, node, jacobian):
        stiffnesses = {}
        for force_field in _check_linear(node):
            # df/dx, whose opposite is the stiffness
            derivative = force_field.assembleKMatrix()
            if derivative.shape != (jacobian.shape[0], jacobian.shape[0]):
                raise ReductionError(f"{force_field.getPathName()}: its matrix {derivative.shape} does not match the "
                                     f"{jacobian.shape[0]} degrees of freedom of the reduced state")
            stiffnesses[force_field.name.value] = -(jacobian.T @ (derivative @ jacobian))
        return stiffnesses

    def fit(self, records):
        # The records are identical: the stiffness is constant
        stiffness = sum(np.asarray(matrices)[-1] for matrices in records.values())
        stiffness = (stiffness + stiffness.T) / 2
        print(f"[mor] {', '.join(records)}: replaced by a reduced stiffness of size {len(stiffness)}", flush=True)
        return ReducedStiffness(records, stiffness)
