"""Warnings of the previous API of mor, based on the generation of scene files"""
import warnings


def warn_deprecated(name, replacement):
    warnings.warn(f"{name} is deprecated and will be removed: use {replacement} instead. "
                  "See the migration guide in the README of mor", FutureWarning, stacklevel=3)
