"""
Computation of a reduced model from simulations of the original scene.

There are two steps: the reduced space, then the approximation of the forces in this space. A third one is optional: the
approximation of the contact forces. In each step, a simulation produces records, then a method fits a part of the model
on them. The records are saved next to the model, so that the fit can be done again without any simulation.
"""
import multiprocessing
import os
import pickle
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass

import numpy as np
import Sofa
import Sofa.Simulation

from .apply import apply
from .methods import POD, ElementSampling, NonnegativeFactorization
from .model import ReducedModel, ReductionError, load_arrays, save_arrays
from .training import ContactReductionTraining, HyperReductionTraining

# In the directory of the model. Not used by the reduced scene
DISPLACEMENTS_FILE = os.path.join("records", "displacements.npy")
FORCES_FILE = os.path.join("records", "forces.npz")
CONTACTS_FILE = os.path.join("records", "contacts.npz")

# The records of the forces are compressed by the method each time there are this many new ones
RECORDS_PER_COMPRESSION = 50


def train(create_scene, node, output, excitation=None, nb_steps=1000, sampling_period=10,
          space=POD(), hyper_reduction=ElementSampling(), nb_processes=1, contact_reduction=None):
    """
    Compute a reduced model, and save it: train_space, then train_hyper_reduction and train_contact_reduction.

    The reduced model is only able to reproduce what happens in the simulations: they must cover the whole range
    of motions expected in the reduced scene.

    :param create_scene: Function creating the original scene in the root node given as a parameter
    :param node: Path of the node to reduce, from the root, e.g. "physics" or "robot/leg"
    :param output: Directory where the model is saved
    :param excitation: Function excitation(node, time) called before each time step to move the object, where node is
        the node to reduce. Use node.getRoot() to access the rest of the scene. In the second simulation, the path of
        the node is different. It can also be a list of functions: there is one simulation for each of them.
        None: the scene moves by itself. See the module mor.excitations for ready-made ones.
    :param nb_steps: Number of time steps of each simulation
    :param sampling_period: Number of time steps between two records
    :param space: Method computing the reduced space, with its options, e.g. POD(tolerance=1e-4)
    :param hyper_reduction: Method approximating the forces, with its options, e.g. ElementSampling(tolerance=1e-3).
        None: the forces are not approximated
    :param nb_processes: Number of excitations simulated at the same time, each one in its own process. The result does
        not depend on it. If it is greater than 1:
        - create_scene, the excitations and the methods must be picklable: functions defined at the top level of a
          module, not lambdas or nested functions. Use functools.partial to give them parameters,
        - the script must call this function under `if __name__ == "__main__":`
    :param contact_reduction: Method approximating the contact forces, with its options, e.g.
        NonnegativeFactorization(tolerance=0.1). None: there is one constraint per contact, as in the original scene
    :return: The ReducedModel
    """
    methods = [method for method in (hyper_reduction, contact_reduction) if method is not None]
    if methods:
        # Fail before the first simulation
        with _scene(create_scene, node) as (_, scene_node):
            for method in methods:
                method.check(scene_node)

    model = train_space(create_scene, node, output, excitation, nb_steps, sampling_period, space, nb_processes)
    if hyper_reduction is not None:
        model = train_hyper_reduction(create_scene, node, output, excitation, nb_steps, sampling_period,
                                      hyper_reduction, nb_processes)
    if contact_reduction is not None:
        model = train_contact_reduction(create_scene, node, output, excitation, nb_steps, sampling_period,
                                        contact_reduction, nb_processes)
    return model


def train_space(create_scene, node, output, excitation=None, nb_steps=1000, sampling_period=10, method=POD(),
                nb_processes=1):
    """
    First step: simulate the original scene, and compute the reduced space from the displacements.

    An existing model in the directory is replaced. See train for the parameters.
    """
    records = [record for simulation in _simulate("displacements", create_scene, node, excitation, nb_steps,
                                                  sampling_period, _DisplacementRecorder(), nb_processes)
               for record in simulation]
    displacements = np.array([displacement for displacement, _ in records])
    if np.abs(displacements).max() <= 1e-10 * max(size for _, size in records):
        # The modes would be computed from rounding errors
        raise ValueError("The object does not move in the simulation: there is no displacement to learn from")
    path = _records_path(output, DISPLACEMENTS_FILE)
    np.save(path, displacements.T)
    return fit_space(output, method)


def fit_space(output, method=POD()):
    """
    Compute the reduced space again, from the displacements saved by train_space: there is no simulation.

    The approximations of the forces and of the contacts are removed from the model, because they depend on the space.
    """
    displacements = np.load(_existing_records(output, DISPLACEMENTS_FILE, "train_space"))
    model = ReducedModel(method.fit(displacements))

    for file, name in ((FORCES_FILE, "forces"), (CONTACTS_FILE, "contacts")):
        path = os.path.join(output, file)
        if os.path.isfile(path):
            print(f"[mor] The space changes: the previous approximation of the {name} is removed", flush=True)
            os.remove(path)
    model.save(output)
    print(f"[mor] {model.space.nb_coordinates} reduced coordinates, for {3 * model.space.nb_nodes} "
          "degrees of freedom", flush=True)
    return model


def train_hyper_reduction(create_scene, node, output, excitation=None, nb_steps=1000, sampling_period=10,
                          method=ElementSampling(), nb_processes=1):
    """
    Second step: simulate the scene in the reduced space, and compute the approximation of the forces.

    The directory must contain a model: the result of train_space, or any other saved ReducedModel. Its approximation
    of the forces, if any, is replaced. See train for the other parameters.
    """
    model = ReducedModel.load(output)
    if not method.needs_motion:
        excitation, nb_steps, sampling_period, nb_processes = None, 1, 1, 1
    simulations = _simulate("forces", create_scene, node, excitation, nb_steps, sampling_period,
                            _ForcesRecorder(model, method), nb_processes)
    _save_records(output, FORCES_FILE, method, simulations)
    return fit_hyper_reduction(output, method)


def fit_hyper_reduction(output, method=ElementSampling()):
    """
    Compute the approximation of the forces again, from the records saved by train_hyper_reduction: there is no
    simulation. The method must be the same, but its options can be different.
    """
    records = _load_records(output, FORCES_FILE, method, "train_hyper_reduction")
    model = ReducedModel.load(output)
    model.hyper_reduction = method.fit(records)
    model.save(output)
    return model


def train_contact_reduction(create_scene, node, output, excitation=None, nb_steps=1000, sampling_period=10,
                            method=NonnegativeFactorization(), nb_processes=1):
    """
    Optional third step: simulate the scene with the reduced model, and compute the approximation of the contact forces.

    The directory must contain a model, with or without approximation of the forces. Its contact reduction, if any, is
    replaced. The sampling period must be short enough to record the contacts. See train for the other parameters.
    """
    model = ReducedModel.load(output)
    simulations = _simulate("contacts", create_scene, node, excitation, nb_steps, sampling_period,
                            _ContactsRecorder(model, method), nb_processes)
    _save_records(output, CONTACTS_FILE, method, simulations)
    return fit_contact_reduction(output, method)


def fit_contact_reduction(output, method=NonnegativeFactorization()):
    """
    Compute the approximation of the contact forces again, from the records saved by train_contact_reduction: there is
    no simulation. The method must be the same, but its options can be different.
    """
    records = _load_records(output, CONTACTS_FILE, method, "train_contact_reduction")
    model = ReducedModel.load(output)
    model.contact_reduction = method.fit(records)
    model.save(output)
    return model


def _save_records(output, file, method, simulations):
    records = method.compress(_concatenate(simulations))
    save_arrays(_records_path(output, file),
                {"method": np.array(type(method).__name__), **{f"forces/{name}": records[name] for name in records}})


def _load_records(output, file, method, function):
    arrays = load_arrays(_existing_records(output, file, function))
    if "method" not in arrays or any(name.startswith("arr_") for name in arrays):
        raise ValueError(f"The forces have been recorded by an older version: call {function}")
    if arrays["method"] != type(method).__name__:
        raise ValueError(f"The forces have been recorded for the method {arrays['method']}, "
                         f"not {type(method).__name__}: call {function}")
    prefix = "forces/"
    return {name[len(prefix):]: array for name, array in arrays.items() if name.startswith(prefix)}


def _records_path(output, file):
    path = os.path.join(output, file)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


def _existing_records(output, file, function):
    path = os.path.join(output, file)
    if not os.path.isfile(path):
        raise FileNotFoundError(f"There is no file {path}: call {function} first")
    return path


def _concatenate(records):
    """Concatenate dictionaries of arrays along their first axis"""
    return {name: np.concatenate([r[name] for r in records]) for name in records[0]}


class _ListOfRecords(list):
    def add(self, record):
        self.append(record)

    def result(self):
        return list(self)


class _CompressedRecords:
    """Records of the forces, compressed regularly by the method, so that they are never all in memory"""

    def __init__(self, method):
        self.method = method
        self.compressed = None
        self.pending = []

    def add(self, record):
        self.pending.append(record)
        if len(self.pending) == RECORDS_PER_COMPRESSION:
            self._compress()

    def result(self):
        self._compress()
        return self.compressed

    def _compress(self):
        if not self.pending:
            return
        batch = self.method.compress({name: np.array([r[name] for r in self.pending]) for name in self.pending[0]})
        self.pending = []
        self.compressed = batch if self.compressed is None else self.method.compress(
            _concatenate([self.compressed, batch]))


class _DisplacementRecorder:
    def prepare(self, node):
        pass

    def new_records(self):
        return _ListOfRecords()

    def record(self, node):
        """Displacements, and size of the object"""
        state = node.getMechanicalState()
        rest_position = state.rest_position.value
        return (state.position.value - rest_position).ravel(), np.ptp(rest_position, axis=0).max()


@dataclass
class _ForcesRecorder:
    model: ReducedModel
    method: HyperReductionTraining

    def prepare(self, node):
        self.method.check(node)
        self.method.prepare(node)
        apply(node, self.model, hyper_reduction=False, contact_reduction=False)

    def new_records(self):
        return _CompressedRecords(self.method)

    def record(self, node):
        reduced_state = list(node.parents)[0].getMechanicalState()
        return self.method.record(node, self.model.space.jacobian(reduced_state.position.value.ravel()))


@dataclass
class _ContactsRecorder:
    model: ReducedModel
    method: ContactReductionTraining

    def prepare(self, node):
        self.method.check(node)
        self.method.prepare(node)
        apply(node, self.model, contact_reduction=False)

    def new_records(self):
        return _CompressedRecords(self.method)

    def record(self, node):
        return self.method.record(node)


def _simulate(name, create_scene, node, excitation, nb_steps, sampling_period, recorder, nb_processes):
    """Simulate the scene once for each excitation, and return the records of each one, in the order of the excitations"""
    if nb_steps < sampling_period:
        raise ValueError("nb_steps must be greater than sampling_period")
    if nb_processes < 1:
        raise ValueError("nb_processes must be at least 1")
    excitations = excitation if isinstance(excitation, (list, tuple)) else [excitation]
    simulations = [(f"{name}: simulation {i + 1}/{len(excitations)}, {nb_steps} steps",
                    create_scene, node, function, nb_steps, sampling_period, recorder)
                   for i, function in enumerate(excitations)]

    nb_processes = min(nb_processes, len(simulations))
    if nb_processes == 1:
        results = [_simulate_one(*simulation) for simulation in simulations]
    else:
        results = _simulate_in_parallel(simulations, nb_processes)
    return results


def _simulate_in_parallel(simulations, nb_processes):
    try:
        pickle.dumps(simulations)
    except (pickle.PicklingError, AttributeError, TypeError) as error:
        raise ValueError("With several processes, create_scene, the excitations and the methods must be defined at the "
                         "top level of a module: not lambdas or nested functions. Use functools.partial to give them "
                         f"parameters ({error})") from error

    # A forked process would inherit the state of SOFA: always start new ones
    executor = ProcessPoolExecutor(nb_processes, mp_context=multiprocessing.get_context("spawn"))
    try:
        futures = [executor.submit(_simulate_one, *simulation) for simulation in simulations]
        return [future.result() for future in futures]
    finally:
        # If a simulation fails, do not start the others
        executor.shutdown(cancel_futures=True)


def _simulate_one(title, create_scene, path, excitation, nb_steps, sampling_period, recorder):
    print(f"[mor] {title}", flush=True)
    records = recorder.new_records()
    with _scene(create_scene, path) as (root, node):
        recorder.prepare(node)
        _run(root, node, excitation, nb_steps, sampling_period, lambda: records.add(recorder.record(node)))
    return records.result()


@contextmanager
def _scene(create_scene, path):
    root = Sofa.Core.Node("root")
    try:
        create_scene(root)
        node = root
        for name in path.strip("@/").split("/"):
            node = node.getChild(name)
            if node is None:
                raise ReductionError(f"There is no node {path} in the scene")
        yield root, node
    finally:
        Sofa.Simulation.unload(root)


def _run(root, node, excitation, nb_steps, sampling_period, record):
    Sofa.Simulation.initRoot(root)
    checker = node.getObject("space_checker")
    if checker is not None and checker.problem:
        raise ReductionError(checker.problem)
    state = node.getMechanicalState()
    dt = root.dt.value
    for step in range(nb_steps):
        if excitation is not None:
            excitation(node, step * dt)
        Sofa.Simulation.animate(root, dt)
        if (step + 1) % sampling_period == 0:
            if not np.all(np.isfinite(state.position.value)):
                raise ReductionError(f"The simulation diverged before the step {step + 1}")
            record()
