# -*- coding: utf-8 -*-
"""
**Set of Function/Class to perform Model Reduction**

**Content:**

"""
from mor._deprecation import warn_deprecated
warn_deprecated("mor.reduction", "mor.train, or mor.train_space and mor.train_hyper_reduction")

__all__=["reduceModel","script","container"]

from mor.reduction.reduceModel import ReduceModel