# mor

Computes a reduced model of a SOFA object, and runs a scene with it, without rewriting the scene. Requires SofaPython3
and NumPy.

The subpackages `mor.reduction`, `mor.animation`, `mor.wrapper`, `mor.utility` and `mor.gui` are the previous API,
which generated new scene files. They are deprecated and will be removed: see the [migration guide](#migration-from-the-previous-api).

## Use a reduced model

```python
import mor

def createScene(root):
    original_scene.createScene(root)
    mor.apply(root.physics, "path/to/the/model")
```

`apply` must be called at the end of `createScene`. It moves the node under a new node `physics_reduced`, containing
the reduced coordinates and the solver. The mapped nodes (actuators, collision, visual...) follow.

| Option | Default | |
|---|---|---|
| `hyper_reduction` | `True` | Use the approximation of the forces contained in the model. If `False`, all the elements are computed |
| `contact_reduction` | `True` | Use the approximation of the contact forces contained in the model. If `False`, there is one constraint per contact |
| `constant_jacobians` | `False` | Faster assembly, valid only if the mappings are linear and the sparsity pattern of the stiffness never changes. Compatible with the Lagrangian contacts (`FreeMotionAnimationLoop`), not with the penalty contacts |

The node must contain the mechanical state, the integration scheme and the linear solver. The scenes which cannot be
reduced are refused with a `ReductionError`, before any modification.

## Compute a reduced model

```python
def move(node, time):
    """Called before each time step, to make the object move"""
    node.getRoot().target.target_state.position.value = [...]

mor.train(original_scene.createScene, "physics", "path/to/the/model", excitation=move, nb_steps=1000)
```

The scene is simulated twice: to compute the reduced space, then to compute the approximation of the forces. The reduced
model only reproduces the kind of motions seen in these simulations.

A reduced model combines independent methods:

| Parameter of `train` | Role | Available |
|---|---|---|
| `space` | Positions of the nodes from a few reduced coordinates | `POD(tolerance=1e-3)` or `POD(nb_modes=10)`, not both |
| `hyper_reduction` | Approximation of the forces, to avoid computing all the elements | `ElementSampling(tolerance=1e-2)`, `ConstantStiffness()`, `None` |
| `contact_reduction` | Approximation of the contact forces, to solve fewer constraints | `None` (default), `NonnegativeFactorization(tolerance=0.1)` or `NonnegativeFactorization(nb_modes=10)` |

If the object is not attached, e.g. a walking robot, add translation modes: `POD(translations="xyz")`.

`ElementSampling` works on the force fields of the reduced node, and of its child nodes without a mechanical state.
They must be able to select their elements:
- the force fields with the Data `elementIndices` and `elementGradients`, such as `CorotationalFEMForceField` or
  `HyperelasticityFEMForceField`;
- these older force fields, replaced automatically by their version of this plugin, with the same name and the same
  parameters: `TetrahedronFEMForceField`, `TetrahedralCorotationalFEMForceField`, `HexahedronFEMForceField` and
  `TriangleFEMForceField` with `method="large"`, `TetrahedronHyperelasticityFEMForceField`, and
  `RestShapeSpringsForceField` without `activeDirections`, all with the template `Vec3`. As the component is replaced,
  the Python variables pointing to it are no longer valid after `train` or `apply`.

A force field which produces no force during the training is kept with all its elements, and a message tells it: add an
excitation loading it to select its elements.

`ConstantStiffness` is exact, and faster, for linear elasticity: `LinearSmallStrainFEMForceField`, and
`TetrahedronFEMForceField` and `HexahedronFEMForceField` with `method="small"`. Their reduced stiffness is computed once, from a single time step,
and they are replaced by a `ReducedStiffnessForceField` on the reduced coordinates. The other force fields are kept,
with all their elements. It requires a linear reduced space, such as `POD`. A `VonMisesStress` linked to a replaced
`LinearSmallStrainFEMForceField` still works: see `examples/cantileverBeam`.

Points fixed by very stiff springs are better fixed by a `FixedProjectiveConstraint`: it is removed from the reduced
model, as the reduced space does not move these points.

### Reduction of the contacts

When a fine surface is in contact, most of the time is spent in the constraint solver. With `contact_reduction`, the
contact forces are nonnegative combinations of a few contact modes, and there is one constraint per mode instead of one
per contact. The modes are computed from a third simulation, done with the reduced model: see `examples/SphereOnAPlane`.

- The object must have exactly one collision model, a `PointCollisionModel`, without self-collision. The other objects
  can have any collision model.
- The response must be `FrictionContactConstraint`, with or without friction. `apply` changes it only for the contacts of
  the reduced object. The contacts between two objects which both have contact modes are not reduced.
- The other objects must not have their own `contactResponse`: SOFA would use the response of the scene for their contacts
  with the reduced object, without the contact modes. There is a warning at the initialization in this case.
- A point which never touches anything in the training has no contact force in the reduced scene: **it goes through the
  obstacles**. The training must cover all the zones of contact.
- The contacts are not enforced point by point, but on average on each mode: small penetrations are possible. Use a lower
  tolerance, or more modes, to reduce them.
- `sampling_period` must be short enough to record the contacts.
- The friction coefficient is not in the model: it is read in the scene by `apply`, and can differ from the training. But
  the friction changes the motion, and the reduced model only reproduces the motions and the contact zones of the training.

### Ready-made excitations

| In `mor.excitations` | |
|---|---|
| `Ramp("north/cable", increment=5, maximum=40)` | Increases the value of a cable or a pressure step by step |
| `Circle("/actuator/state", radius=10)` | Moves the points of a `MechanicalObject` along a circle |
| `all_combinations([ramp1, ramp2, ...])` | One simulation for each combination of excitations: none, each one, each pair... |

The paths start from the node to reduce, or from the root if they begin with `/`. `Ramp` and `Circle` have a property
`nb_steps`: the number of time steps they need.

### In parallel

`excitation` can be a list: there is one simulation for each element. With `nb_processes=4`, four of them run at the
same time, each one in its own process. The result is the same. The processes must be able to import what they run:

- the scene and the excitations are functions defined at the top level of a module, not lambdas or nested functions.
  Use `functools.partial` to give them parameters,
- the script calls `train` under `if __name__ == "__main__":`.

See `examples/softRobots/diamond/DiamondRobot_train.py`.

### Step by step

`train` calls one function per step, which can also be used separately, for example to look at the reduced space before
continuing, or to start from existing modes:

```python
mor.train_space(create_scene, "physics", "my_model", excitation=move, method=mor.POD(tolerance=1e-3))
mor.train_hyper_reduction(create_scene, "physics", "my_model", excitation=move,
                          method=mor.ElementSampling(tolerance=1e-2))
mor.train_contact_reduction(create_scene, "physics", "my_model", excitation=move,  # optional
                            method=mor.NonnegativeFactorization(tolerance=0.1))
```

They save what they record during the simulations. To try other options without simulating again:

```python
mor.fit_space("my_model", mor.POD(tolerance=1e-4))  # train_hyper_reduction must be called again afterwards
mor.fit_hyper_reduction("my_model", mor.ElementSampling(tolerance=1e-3))
mor.fit_contact_reduction("my_model", mor.NonnegativeFactorization(nb_modes=20))
```

If the scene or the excitation changes, the simulations must be done again: call the functions `train...`.

## Add a method

A method is a file in `methods/`, with two classes:

| | Space | Hyper-reduction | Contact reduction |
|---|---|---|---|
| Training: its options, and `fit` | `SpaceTraining` | `HyperReductionTraining` | `ContactReductionTraining` |
| Result: saved in the model, and applied on the scene | `ReducedSpace` | `HyperReduction` | `ContactReduction` |

Different trainings can give the same kind of result: any method computing deformation modes returns a `LinearSpace`,
and has nothing else to implement than `fit`. The methods can also be defined outside of this package: the module must
be imported before loading the model.

## Files

A model is a directory containing two files, whatever the methods:
- `model.json`: the format version, the type of each part and its small values (e.g. the names of the force fields),
- `model.npz`: all the arrays, compressed, named after their part (`space/modes`, `hyper_reduction/stiffness`,
  `hyper_reduction/selections/0/indices`...).

The same training gives the same files (no date in `model.npz`). The folder `records` is only used by the functions
`fit_...`: it can be deleted. The records of the forces are compressed by the method (`compress`): for
`ElementSampling`, the R factor of a QR decomposition, which gives exactly the same selection with at most one row per
element, whatever the number of records.

- Examples: each folder of `examples` contains the original scene, the training (`..._train.py`), the reduced scene
  (`..._reduced.py`) and the model (`..._model`)
- Several reduced models in the same scene, in contact: `examples/crossedBeams`, and
  `examples/softRobots/pinchingFingers` (two reduced fingers gripping a ball which is not reduced). Call `train`, then `apply`, for each object
- Tests: `python -m unittest discover -s ModelOrderReduction_test/python`

## Migration from the previous API

The previous API generated a copy of the scene for each phase of the reduction, and a reduced scene at the end. The new
one simulates the original scene directly, and the model is applied to the original scene.

| Previous API | New API |
|---|---|
| `ReduceModel(originalScene, nodeToReduce, ...)` then `performReduction()` | `mor.train(module.createScene, "node", "model_directory")` |
| `phase1`, `phase2`: snapshots and modes | `mor.train_space`, then `mor.fit_space` to recompute from the records |
| `phase3`, `phase4`: forces of the elements, and their selection | `mor.train_hyper_reduction`, then `mor.fit_hyper_reduction` |
| `tolModes` | `mor.POD(tolerance=...)`, or `mor.POD(nb_modes=...)` |
| `tolGIE` | `mor.ElementSampling(tolerance=...)` |
| `lambdaDumper.py`, `MORContactMapping`, `readLambdaFilesAndComputeNNMF` | `mor.train_contact_reduction` |
| `MORFrictionContact` and the files of the contact modes in the scene | `mor.apply` |
| `ObjToAnimate(path, incr, incrPeriod, rangeOfAction)` | `Ramp(path, increment, maximum, steps_per_increment)` |
| `ObjToAnimate(path, "doingCircle", ...)` | `Circle(path, radius, increment, maximum, steps_per_increment)` |
| `ObjToAnimate(path, "doingNothing", ...)` | `excitation=None` |
| `listObjToAnimate` | `excitation=all_combinations([...])` |
| `addRigidBodyModes=[1, 1, 1]` | `mor.POD(translations="xyz")` |
| `nbrCPU` | `nb_processes` |
| The generated reduced scene, `packageName`, `addToLib` | `mor.apply(node, "model_directory")` in the original scene |
| The files of a reduction already done (modes, RID, weights) | `mor.load_legacy_model(...)`, then `mor.apply` |
| The GUI | No equivalent |

The integration scheme and the linear solver must be in the reduced node: move them there if they are in a parent node.
