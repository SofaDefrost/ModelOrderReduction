# -*- coding: utf-8 -*-
"""
Model order reduction of SOFA scenes.

Compute a reduced model, once:

    mor.train(original_scene.createScene, "physics", "path/to/the/model", excitation=move)

Use it:

    def createScene(root):
        original_scene.createScene(root)
        mor.apply(root.physics, "path/to/the/model")

See README.md.

The subpackages reduction, animation, wrapper, utility, controller and gui are the previous API, based on the
generation of scene files. They are deprecated and will be removed: see the migration guide in README.md.
"""
from . import excitations
from .apply import apply
from .legacy_model import load_legacy_model
from .methods import POD, ConstantStiffness, ElementSampling, NonnegativeFactorization
from .model import ReducedModel, ReductionError
from .train import (fit_contact_reduction, fit_hyper_reduction, fit_space, train, train_contact_reduction,
                    train_hyper_reduction, train_space)

__all__ = ["POD", "ConstantStiffness", "ElementSampling", "NonnegativeFactorization", "ReducedModel", "ReductionError",
           "apply", "excitations", "fit_contact_reduction", "fit_hyper_reduction", "fit_space", "load_legacy_model",
           "train", "train_contact_reduction", "train_hyper_reduction", "train_space"]
