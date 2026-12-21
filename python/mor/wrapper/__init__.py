# -*- coding: utf-8 -*-
"""
**Set of functions to modify the SOFA scene during its construction**

**Content:**

"""
from mor._deprecation import warn_deprecated
warn_deprecated("mor.wrapper", "mor.apply on the original scene")

__all__=["replaceAndSave"]
from mor.wrapper.replaceAndSave import MORreplace

