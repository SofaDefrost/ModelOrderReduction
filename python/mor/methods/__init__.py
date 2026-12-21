"""
Reduction methods, one file for each of them.

A method has two classes: the training, with its options, and its result, which is a part of the reduced model.
See the base classes SpaceTraining, HyperReductionTraining and ContactReductionTraining (training.py), ReducedSpace,
HyperReduction and ContactReduction (model.py).
"""
from .constant_stiffness import ConstantStiffness, ReducedStiffness
from .contact_modes import ContactModes, NonnegativeFactorization
from .element_sampling import ElementSampling, ElementSelection, WeightedElements
from .pod import POD, LinearSpace

__all__ = ["POD", "ConstantStiffness", "ContactModes", "ElementSampling", "ElementSelection", "LinearSpace",
           "NonnegativeFactorization", "ReducedStiffness", "WeightedElements"]
