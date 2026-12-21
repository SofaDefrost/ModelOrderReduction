# -*- coding: utf-8 -*-
"""
**Set of class/functions used to created the MOR GUI**

**Content:**

.. autosummary::
    :toctree: _autosummary

    mor.gui.ui_design
    mor.gui.ui_mor
    mor.gui.utility
    mor.gui.widget

"""
from mor._deprecation import warn_deprecated
warn_deprecated("mor.gui", "mor.train and mor.apply")

__all__=["ui_design","ui_mor","utility","widget"]

# from ui_mor import UI_mor
