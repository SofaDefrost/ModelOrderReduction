"""
Tests of the package mor (its new API). Run with: python -m unittest discover -s ModelOrderReduction_test/python

When the modes are the canonical basis of the free degrees of freedom, nothing is lost by the reduction:
the reduced scene must behave exactly as the original scene.
"""
import functools
import itertools
import os
import tempfile
import unittest

import numpy as np
import scipy.sparse
import Sofa
import Sofa.Simulation

import mor
from mor.excitations import Circle, Ramp, all_combinations
from mor.methods.element_sampling import (ElementSelection, WeightedElements, _SelectedColumns, _selectable_version,
                                              project_element_forces, select_elements)
from mor.methods.constant_stiffness import ReducedStiffness
from mor.methods.contact_modes import ContactModes, compute_contact_modes, normal_forces
from mor.methods.pod import LinearSpace, compute_modes
from mor.model import HyperReduction, ReducedModel
from mor.training import HyperReductionTraining, SpaceTraining

SHAPE = (5, 2, 2)  # number of nodes along each axis
NB_NODES = int(np.prod(SHAPE))
NB_ELEMENTS = 4
FIXED = [i for i in range(NB_NODES) if i % SHAPE[0] == 0]


def create_beam(root, young_modulus=2e3, force_field="CorotationalFEMForceField", constraint="FixedProjectiveConstraint",
                correction=None, solver="SparseLDLSolver", fem_options={}):
    """A cantilever beam, with a mapped point"""
    root.dt = 0.01
    root.gravity = [0, -10, 0]
    root.addObject("RequiredPlugin", pluginName=["Sofa.Component", "ModelOrderReduction"])
    root.addObject("FreeMotionAnimationLoop" if correction else "DefaultAnimationLoop")
    if correction:
        root.addObject("BlockGaussSeidelConstraintSolver", maxIterations=1000, tolerance=1e-14)

    nodes = [[x, y, z] for z, y, x in itertools.product(*(range(n) for n in reversed(SHAPE)))]
    i = np.array([0, 1, SHAPE[0] + 1, SHAPE[0]])
    hexahedra = [np.concatenate([i, i + SHAPE[0] * SHAPE[1]]) + x for x in range(NB_ELEMENTS)]

    with root.addChild("before") as before:
        before.addObject("MechanicalObject", name="dummy")
    with root.addChild("beam") as beam:
        beam.addObject("EulerImplicitIntegrationScheme", rayleighStiffness=0.01)
        beam.addObject(solver, template="CompressedRowSparseMatrixMat3x3")
        beam.addObject("MeshTopology", name="topology", position=nodes, hexahedra=[h.tolist() for h in hexahedra])
        beam.addObject("MechanicalObject", template="Vec3", name="dofs", position=nodes)
        beam.addObject("UniformMass", totalMass=1)
        if force_field == "CorotationalFEMForceField":
            beam.addObject(force_field, template="Vec3,Hexahedron", name="fem", youngModulus=young_modulus, poissonRatio=0.3,
                           **fem_options)
        else:
            beam.addObject(force_field, name="fem", youngModulus=young_modulus, poissonRatio=0.3, **fem_options)
        if constraint:
            beam.addObject(constraint, indices=FIXED)
        with beam.addChild("tip") as tip:
            tip.addObject("MechanicalObject", template="Vec3", name="tip_state", position=[[SHAPE[0] - 1, 0.5, 0.5]])
            tip.addObject("BarycentricMapping", input="@../dofs", output="@tip_state")
            if correction:
                tip.addObject("FixedLagrangianConstraint", indices=[0])
        if correction:
            beam.addObject(correction)
    with root.addChild("after") as after:
        after.addObject("MechanicalObject", name="dummy")
    return beam


def simulate(root, beam, nb_steps=50):
    Sofa.Simulation.initRoot(root)
    for _ in range(nb_steps):
        Sofa.Simulation.animate(root, root.dt.value)
    result = beam.dofs.position.value.copy(), beam.tip.tip_state.position.value.copy()
    Sofa.Simulation.unload(root)
    return result


class TestApply(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = directory.name

    def model(self, fixed=FIXED, selections=(), nb_nodes=NB_NODES):
        free = [3 * i + d for i in range(nb_nodes) if i not in fixed for d in range(3)]
        model = ReducedModel(LinearSpace(np.eye(3 * nb_nodes)[:, free]),
                             WeightedElements(selections) if selections else None)
        model.save(self.directory)
        return model

    def run_beam(self, model=None, apply_options={}, **scene_options):
        root = Sofa.Core.Node("root")
        beam = create_beam(root, **scene_options)
        if model is not None:
            mor.apply(beam, model, **apply_options)
        return simulate(root, beam)

    def assert_same(self, a, b, tolerance=1e-8):
        for x, y in zip(a, b):
            np.testing.assert_allclose(x, y, atol=tolerance, rtol=0)

    def assert_refused(self, expected_message, model=None, **scene_options):
        root = Sofa.Core.Node("root")
        beam = create_beam(root, **scene_options)
        before = [c.getPathName() for c in beam.objects]
        with self.assertRaisesRegex(mor.ReductionError, expected_message):
            mor.apply(beam, model or self.model())
        self.assertEqual([c.getPathName() for c in beam.objects], before)

    def test_complete_basis(self):
        reference = self.run_beam()
        self.assertGreater(np.abs(reference[1] - [SHAPE[0] - 1, 0.5, 0.5]).max(), 0.1, "the beam must bend")
        self.assert_same(self.run_beam(self.model()), reference)
        self.assert_same(self.run_beam(self.model(), dict(constant_jacobians=True)), reference)

    def test_asymmetric_stiffness(self):
        options = dict(solver="EigenSparseLU", fem_options=dict(consistentTangent=True, symmetrizeTangent=False))
        self.assert_same(self.run_beam(self.model(), **options), self.run_beam(**options))

    def test_partial_fixed_constraint(self):
        self.assert_same(self.run_beam(self.model(), constraint="PartialFixedProjectiveConstraint"),
                         self.run_beam(constraint="PartialFixedProjectiveConstraint"))

    def test_constraint_corrections(self):
        for correction in ("LinearSolverConstraintCorrection", "GenericConstraintCorrection"):
            with self.subTest(correction):
                reference = self.run_beam(correction=correction)
                self.assertLess(np.abs(reference[1] - [SHAPE[0] - 1, 0.5, 0.5]).max(), 1e-6)
                self.assert_same(self.run_beam(self.model(), correction=correction), reference, 1e-6)

    def test_two_reduced_objects(self):
        """Two objects with different models, interacting through Lagrangian constraints: their tips are attached"""
        def run(reduced):
            root = Sofa.Core.Node("root")
            beam = create_beam(root, correction="LinearSolverConstraintCorrection")
            beam.tip.removeObject(beam.tip.FixedLagrangianConstraint)
            with root.addChild("other") as other:
                other.addObject("EulerImplicitIntegrationScheme")
                other.addObject("SparseLDLSolver", template="CompressedRowSparseMatrixMat3x3")
                other.addObject("MechanicalObject", template="Vec3", name="dofs", position=[[SHAPE[0] - 1, 0.5, 0.5], [9, 0, 0]])
                other.addObject("UniformMass", totalMass=1)
                other.addObject("FixedProjectiveConstraint", indices=[1])
                other.addObject("LinearSolverConstraintCorrection")
            root.addObject("BilateralLagrangianConstraint", template="Vec3", object1="@beam/tip/tip_state",
                           object2="@other/dofs", first_point=[0], second_point=[0])
            if reduced:
                mor.apply(beam, self.model(), constant_jacobians=True)
                mor.apply(other, self.model(fixed=[1], nb_nodes=2), constant_jacobians=True)
            Sofa.Simulation.initRoot(root)
            for _ in range(50):
                Sofa.Simulation.animate(root, root.dt.value)
            result = [state.position.value.copy() for state in (beam.dofs, beam.tip.tip_state, other.dofs)]
            Sofa.Simulation.unload(root)
            return result

        reference = run(False)
        self.assertGreater(np.abs(reference[1] - [SHAPE[0] - 1, 0.5, 0.5]).max(), 0.1, "the beam must bend")
        np.testing.assert_allclose(reference[1][0], reference[2][0], atol=1e-3, err_msg="the tips must be attached")
        self.assert_same(run(True), reference, 1e-6)

    def test_selection_of_elements(self):
        selection = ElementSelection(range(NB_ELEMENTS), [2.0] * NB_ELEMENTS, "fem")
        model = self.model(selections=[selection])
        self.assert_same(self.run_beam(model), self.run_beam(young_modulus=4e3))
        self.assert_same(self.run_beam(model, dict(hyper_reduction=False)), self.run_beam())

    def test_scene_graph(self):
        root = Sofa.Core.Node("root")
        beam = create_beam(root)
        reduced = mor.apply(beam, self.model())
        self.assertEqual([c.name.value for c in root.children], ["before", "beam_reduced", "after"])
        self.assertEqual(reduced.getPathName(), "/beam_reduced")
        self.assertEqual(beam.getPathName(), "/beam_reduced/beam")

    def test_existing_selection(self):
        root = Sofa.Core.Node("root")
        beam = create_beam(root)
        beam.fem.elementIndices.value = [0]
        with self.assertRaisesRegex(mor.ReductionError, "already has a selection"):
            mor.apply(beam, self.model(selections=[ElementSelection([0], [1])]))

    def test_saved_model(self):
        model = self.model(selections=[ElementSelection([2, 0], [1 / 3, 2])])
        loaded = ReducedModel.load(self.directory)
        np.testing.assert_array_equal(loaded.space.modes, model.space.modes)
        selection, = loaded.hyper_reduction.selections
        np.testing.assert_array_equal(selection.indices, [2, 0])
        np.testing.assert_array_equal(selection.weights, [1 / 3, 2])
        self.assert_same(self.run_beam(self.directory), self.run_beam(model))

    def test_refused_scenes(self):
        self.assert_refused("only with the method large", self.model(selections=[ElementSelection([0], [1])]),
                            force_field="HexahedronFEMForceField", fem_options={"method": "polar"})
        self.assert_refused("already has a selection", self.model(selections=[ElementSelection([0], [1])]),
                            force_field="HyperReducedHexahedronFEMForceField", fem_options={"performECSW": True})
        self.assert_refused("its name is 'fem'", self.model(selections=[ElementSelection([0], [1], "other")]))
        self.assert_refused("UncoupledConstraintCorrection is not supported", correction="UncoupledConstraintCorrection")
        self.assert_refused("LinearMovementProjectiveConstraint", constraint="LinearMovementProjectiveConstraint")

        root = Sofa.Core.Node("root")
        beam = create_beam(root)
        with self.assertRaisesRegex(mor.ReductionError, "is mapped"):
            mor.apply(beam.tip, self.model())
        with self.assertRaisesRegex(mor.ReductionError, "MechanicalObject"):
            mor.apply(root.addChild("empty"), self.model())
        beam.tip.addObject("RestShapeSpringsForceField", name="springs", external_rest_shape="@/after/later", points=[0])
        with self.assertRaisesRegex(mor.ReductionError, "springs: the target of the link external_rest_shape"):
            mor.apply(beam, self.model())

    def test_wrong_number_of_nodes(self):
        self.assert_refused("computed for 12 nodes", self.model(nb_nodes=12))

    def test_boundary_conditions(self):
        for fixed, expected in ((FIXED, None), ([], "The reduced space moves nodes fixed by FixedProjectiveConstraint")):
            root = Sofa.Core.Node("root")
            beam = create_beam(root)
            mor.apply(beam, self.model(fixed=fixed))
            Sofa.Simulation.initRoot(root)
            problem = beam.space_checker.problem
            Sofa.Simulation.unload(root)
            if expected is None:
                self.assertIsNone(problem)
            else:
                self.assertIn(expected, problem)


def create_object(root, force_field, stiffness=1.0, method="large", rayleigh_stiffness=0.0):
    """The beam with one of the force fields of SOFA which cannot select their elements"""
    root.dt = 0.01
    root.gravity = [0, -10, 0]
    root.addObject("RequiredPlugin", pluginName=["Sofa.Component", "ModelOrderReduction"])
    root.addObject("DefaultAnimationLoop")
    nodes = [[x, y, z] for z, y, x in itertools.product(*(range(n) for n in reversed(SHAPE)))]
    i = np.array([0, 1, SHAPE[0] + 1, SHAPE[0]])
    hexahedra = [np.concatenate([i, i + SHAPE[0] * SHAPE[1]]) + x for x in range(NB_ELEMENTS)]
    young_modulus = 2e3 * stiffness
    with root.addChild("object") as node:
        node.addObject("EulerImplicitIntegrationScheme", rayleighStiffness=0.01)
        node.addObject("SparseLDLSolver", template="CompressedRowSparseMatrixMat3x3")
        if force_field == "TriangleFEMForceField":
            # the side y = 0 of the beam, deformed in its plane
            nodes = [n for n in nodes if n[2] == 0]
            triangles = [[x, x + 1, x + SHAPE[0] + 1] for x in range(NB_ELEMENTS)]
            triangles += [[x, x + SHAPE[0] + 1, x + SHAPE[0]] for x in range(NB_ELEMENTS)]
            node.addObject("TriangleSetTopologyContainer", name="topology", position=nodes, triangles=triangles)
        elif force_field in ("HexahedronFEMForceField", "LinearSmallStrainFEMForceField"):
            node.addObject("MeshTopology", name="topology", position=nodes, hexahedra=[h.tolist() for h in hexahedra])
        else:
            # 6 tetrahedra in each hexahedron, around its diagonal 0-6
            tetrahedra = [[h[0], h[a], h[b], h[6]] for h in hexahedra
                          for a, b in ((1, 2), (2, 3), (3, 7), (7, 4), (4, 5), (5, 1))]
            node.addObject("TetrahedronSetTopologyContainer", name="topology", position=nodes,
                           tetrahedra=[[int(i) for i in t] for t in tetrahedra])
        node.addObject("MechanicalObject", template="Vec3", name="dofs", position=nodes)
        node.addObject("UniformMass", totalMass=1)
        fixed = [i for i, n in enumerate(nodes) if n[0] == 0]
        if force_field == "TetrahedronHyperelasticityFEMForceField":
            mu, lame = young_modulus / 2.6, young_modulus * 0.3 / (1.3 * 0.4)
            node.addObject(force_field, name="ff", materialName="NeoHookean", ParameterSet=f"{mu} {lame}")
        elif force_field == "RestShapeSpringsForceField":
            # in a child node, as in STLIB
            fixed = []
            with node.addChild("springs") as springs:
                springs.addObject(force_field, name="ff", stiffness=20 * stiffness, points=list(range(0, len(nodes), 2)))
        elif force_field == "LinearSmallStrainFEMForceField":
            # always linear: no method
            node.addObject(force_field, template="Vec3,Hexahedron", name="ff", youngModulus=young_modulus,
                           poissonRatio=0.3, rayleighStiffness=rayleigh_stiffness)
        else:
            options = {"thickness": 1} if force_field == "TriangleFEMForceField" else {}
            node.addObject(force_field, name="ff", youngModulus=young_modulus, poissonRatio=0.3, method=method,
                           rayleighStiffness=rayleigh_stiffness,
                           **options)
        if fixed:
            node.addObject("FixedProjectiveConstraint", indices=fixed)
    return node


LEGACY_FORCE_FIELDS = {"TetrahedronFEMForceField": 6 * NB_ELEMENTS, "TetrahedralCorotationalFEMForceField": 6 * NB_ELEMENTS,
                       "TetrahedronHyperelasticityFEMForceField": 6 * NB_ELEMENTS,
                       "HexahedronFEMForceField": NB_ELEMENTS, "TriangleFEMForceField": 2 * NB_ELEMENTS,
                       "RestShapeSpringsForceField": NB_NODES // 2}


def in_plane(node, time):
    """Excitation of create_object, also for the triangles"""
    angle = 4 * time
    node.getRoot().gravity.value = [10 * np.sin(angle), -10 * np.cos(angle), 0]


class TestLegacyForceFields(unittest.TestCase):
    """The force fields replaced by their version of ModelOrderReduction, able to select their elements"""

    def trajectory(self, force_field, model=None, replace=False, selection=None, nb_steps=50, **options):
        root = Sofa.Core.Node("root")
        node = create_object(root, force_field, **options)
        if model is not None:
            mor.apply(node, model)
        if replace or selection is not None:
            component = node.getObject("ff") or node.springs.getObject("ff")
        if replace:
            component = _selectable_version(component)
            self.assertEqual(component.getClassName(), "HyperReduced" + force_field)
        if selection is not None:
            component.elementIndices.value = [int(i) for i in selection[0]]
            component.elementWeights.value = [float(w) for w in selection[1]]
        Sofa.Simulation.initRoot(root)
        positions = []
        for step in range(nb_steps):
            in_plane(node, step * root.dt.value)
            Sofa.Simulation.animate(root, root.dt.value)
            positions.append(node.dofs.position.value.copy())
        Sofa.Simulation.unload(root)
        return np.array(positions)

    def test_selection(self):
        rng = np.random.default_rng(0)
        for force_field, nb_elements in LEGACY_FORCE_FIELDS.items():
            with self.subTest(force_field):
                original = self.trajectory(force_field)
                self.assertGreater(np.abs(original - original[0]).max(), 1e-2)
                np.testing.assert_array_equal(self.trajectory(force_field, replace=True), original)

                twice = self.trajectory(force_field, replace=True, selection=(range(nb_elements), [2] * nb_elements))
                np.testing.assert_allclose(twice, self.trajectory(force_field, stiffness=2), atol=1e-12, rtol=0)

                # The indices of the selection and the indices of the elements must not be confused
                indices = rng.permutation(nb_elements)[: 3 * nb_elements // 4]
                weights = rng.uniform(0.5, 2, len(indices))
                all_weights = np.zeros(nb_elements)
                all_weights[indices] = weights
                np.testing.assert_allclose(self.trajectory(force_field, replace=True, selection=(indices, weights)),
                                           self.trajectory(force_field, replace=True,
                                                           selection=(range(nb_elements), all_weights)),
                                           atol=1e-12, rtol=0)

    def test_training(self):
        for force_field in LEGACY_FORCE_FIELDS:
            with self.subTest(force_field), tempfile.TemporaryDirectory() as directory:
                model = mor.train(functools.partial(create_object, force_field=force_field), "object", directory,
                                      excitation=in_plane, nb_steps=100, sampling_period=5,
                                      space=mor.POD(tolerance=1e-4),
                                      hyper_reduction=mor.ElementSampling(tolerance=1e-4))
                self.assertEqual([s.force_field for s in model.hyper_reduction.selections], ["ff"])
                reference = self.trajectory(force_field, nb_steps=100)
                reduced = self.trajectory(force_field, model=model, nb_steps=100)
                error = np.linalg.norm(reduced - reference) / np.linalg.norm(reference - reference[0])
                self.assertLess(error, 1e-2)

    def test_hyper_reduced_version_in_the_scene(self):
        root = Sofa.Core.Node("root")
        node = create_object(root, "HexahedronFEMForceField")
        ff = _selectable_version(node.ff)
        free = [3 * i + d for i in range(NB_NODES) if i not in FIXED for d in range(3)]
        model = ReducedModel(LinearSpace(np.eye(3 * NB_NODES)[:, free]),
                             WeightedElements([ElementSelection([1, 3], [2, 2], "ff")]))
        mor.apply(node, model)
        self.assertIs(node.ff, ff)
        self.assertEqual(list(ff.elementIndices.value), [1, 3])
        Sofa.Simulation.unload(root)


class TestConstantStiffness(unittest.TestCase):
    """Linear force fields replaced by their reduced stiffness"""

    trajectory = TestLegacyForceFields.trajectory

    LINEAR = ("TetrahedronFEMForceField", "HexahedronFEMForceField", "LinearSmallStrainFEMForceField")

    def test_complete_basis(self):
        """Nothing is lost: the reduced scene behaves as the original one"""
        for force_field, rayleigh_stiffness in itertools.product(self.LINEAR, (0.0, 0.1)):
            with self.subTest(force_field, rayleigh_stiffness=rayleigh_stiffness), \
                    tempfile.TemporaryDirectory() as directory:
                options = {"method": "small", "rayleigh_stiffness": rayleigh_stiffness}
                create = functools.partial(create_object, force_field=force_field, **options)
                mor.train_space(create, "object", directory, excitation=in_plane, nb_steps=100, sampling_period=1,
                                method=mor.POD(tolerance=1e-12))
                model = mor.train_hyper_reduction(create, "object", directory, method=mor.ConstantStiffness())
                self.assertEqual(model.hyper_reduction.force_fields, ["ff"])
                stiffness = model.hyper_reduction.stiffness
                np.testing.assert_allclose(stiffness, stiffness.T, atol=1e-12 * np.abs(stiffness).max())
                self.assertGreater(np.linalg.eigvalsh(stiffness).min(), 0)

                reference = self.trajectory(force_field, **options)
                self.assertGreater(np.abs(reference - reference[0]).max(), 1e-2)
                root = Sofa.Core.Node("root")
                node = create_object(root, force_field, **options)
                reduced_node = mor.apply(node, ReducedModel.load(directory))
                self.assertIsNone(node.getObject("ff"))
                self.assertEqual(reduced_node.reduced_stiffness.rayleighStiffness.value, rayleigh_stiffness)
                Sofa.Simulation.unload(root)
                reduced = self.trajectory(force_field, model=directory, **options)
                np.testing.assert_allclose(reduced, reference, atol=1e-6 * np.abs(reference - reference[0]).max(), rtol=0)

    def test_refused(self):
        with tempfile.TemporaryDirectory() as directory:
            create = functools.partial(create_object, force_field="TetrahedronFEMForceField", method="large")
            mor.train_space(create, "object", directory, excitation=in_plane, nb_steps=20, sampling_period=1,
                            method=mor.POD(nb_modes=3))
            with self.assertRaisesRegex(mor.ReductionError, "no linear force field"):
                mor.train_hyper_reduction(create, "object", directory, method=mor.ConstantStiffness())


def swing(node, time):
    angle = 4 * time
    node.getRoot().gravity.value = [0, -10 * np.cos(angle), -10 * np.sin(angle)]


def push_up(node, time):
    node.getRoot().gravity.value = [0, 10, 0]


class TrainingTestCase(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = directory.name

    def trajectory(self, model=None, excitation=swing, nb_steps=200, **options):
        root = Sofa.Core.Node("root")
        beam = create_beam(root)
        if model is not None:
            mor.apply(beam, model, **options)
        Sofa.Simulation.initRoot(root)
        positions = []
        for step in range(nb_steps):
            excitation(beam, step * root.dt.value)
            Sofa.Simulation.animate(root, root.dt.value)
            positions.append(beam.dofs.position.value.copy())
        Sofa.Simulation.unload(root)
        return np.array(positions)

    def relative_error(self, a, b):
        return np.linalg.norm(a - b) / np.linalg.norm(b - b[0])


class TestTrain(TrainingTestCase):
    def test_reproduces_the_training(self):
        model = mor.train(create_beam, "beam", self.directory, excitation=swing, nb_steps=200, sampling_period=5,
                              space=mor.POD(tolerance=1e-3),
                              hyper_reduction=mor.ElementSampling(tolerance=1e-4))
        nb_modes = model.space.nb_coordinates
        self.assertLess(nb_modes, 3 * (NB_NODES - len(FIXED)))
        self.assertEqual([s.force_field for s in model.hyper_reduction.selections], ["fem"])
        np.testing.assert_allclose(model.space.modes.T @ model.space.modes, np.eye(nb_modes), atol=1e-12)

        reference = self.trajectory()
        self.assertLess(self.relative_error(self.trajectory(self.directory, hyper_reduction=False), reference), 5e-3)
        self.assertLess(self.relative_error(self.trajectory(self.directory), reference), 5e-3)

    def test_force_field_without_force(self):
        """A force field never loaded in the training is kept with all its elements"""
        def scene(root):
            beam = create_beam(root)
            # These nodes are fixed: the springs are never stretched
            beam.addObject("RestShapeSpringsForceField", name="springs", points=FIXED, stiffness=100)
            return beam

        model = mor.train(scene, "beam", self.directory, excitation=swing, nb_steps=50, sampling_period=5)
        self.assertEqual([s.force_field for s in model.hyper_reduction.selections], ["fem"])

        root = Sofa.Core.Node("root")
        beam = scene(root)
        mor.apply(beam, self.directory)
        self.assertEqual(beam.springs.getClassName(), "RestShapeSpringsForceField")
        self.assertGreater(len(beam.fem.elementIndices.value), 0)
        Sofa.Simulation.initRoot(root)
        Sofa.Simulation.animate(root, root.dt.value)
        self.assertTrue(np.all(np.isfinite(beam.dofs.position.value)))
        Sofa.Simulation.unload(root)

    def test_several_excitations(self):
        options = dict(nb_steps=100, hyper_reduction=None)
        one = mor.train(create_beam, "beam", self.directory, excitation=push_up, **options)
        both = mor.train(create_beam, "/beam", self.directory, excitation=[push_up, swing], **options)
        self.assertIsNone(both.hyper_reduction)
        # the first motion stays in a plane
        self.assertLess(one.space.nb_coordinates, both.space.nb_coordinates)

    def test_refused(self):
        def train(scene=create_beam, node="beam", **options):
            mor.train(scene, node, self.directory, nb_steps=10, **options)

        with self.assertRaisesRegex(mor.ReductionError, "no node arm"):
            train(node="arm")
        with self.assertRaisesRegex(mor.ReductionError, "HexahedronFEMForceField can select its elements only "
                                                            "with the method large, not 'small'"):
            train(lambda root: create_beam(root, force_field="HexahedronFEMForceField", fem_options={"method": "small"}))
        with self.assertRaisesRegex(mor.ReductionError, "already has a selection"):
            train(lambda root: setattr(create_beam(root).fem.elementIndices, "value", [0]))
        with self.assertRaisesRegex(ValueError, "no displacement"):
            train(lambda root: setattr(create_beam(root).getRoot().gravity, "value", [0, 0, 0]))


def fail(node, time):
    raise RuntimeError("the excitation failed")


class TestParallel(TrainingTestCase):
    def test_same_result(self):
        results = []
        for nb_processes in (1, 2):
            mor.train(create_beam, "beam", self.directory, excitation=[push_up, swing, None], nb_steps=100,
                          nb_processes=nb_processes)
            contents = []
            for name in ("model.json", "model.npz", os.path.join("records", "forces.npz")):
                with open(os.path.join(self.directory, name), "rb") as file:
                    contents.append(file.read())
            results.append(contents)
        self.assertEqual(*results)

    def test_errors(self):
        options = dict(nb_steps=10, nb_processes=2)
        with self.assertRaisesRegex(ValueError, "Use functools.partial"):
            mor.train(create_beam, "beam", self.directory, excitation=[push_up, lambda node, time: None], **options)
        with self.assertRaisesRegex(RuntimeError, "the excitation failed"):
            mor.train(create_beam, "beam", self.directory, excitation=[push_up, fail], **options)
        with self.assertRaisesRegex(ValueError, "at least 1"):
            mor.train(create_beam, "beam", self.directory, nb_processes=0)


class TestTranslations(TrainingTestCase):
    def test_modes(self):
        random = np.random.default_rng(0)
        deformations = random.normal(size=(60, 2)) @ random.normal(size=(2, 30))
        translation = np.tile([1000.0, 0, 0], 20)[:, None] * np.arange(30)
        modes = mor.POD(tolerance=1e-8, translations="zx").fit(deformations + translation).modes
        self.assertEqual(modes.shape, (60, 4))
        np.testing.assert_allclose(modes.T @ modes, np.eye(4), atol=1e-12)
        np.testing.assert_allclose(modes[:, 0], np.tile([0, 0, 1], 20) / np.sqrt(20))
        np.testing.assert_allclose(modes @ (modes.T @ deformations), deformations, atol=1e-6)
        for wrong in ("w", "xx"):
            with self.assertRaisesRegex(ValueError, "letters x, y and z"):
                mor.POD(translations=wrong)

    def test_free_object(self):
        """The beam falls along y in the training, but it can move in the other directions"""
        def free_beam(root):
            return create_beam(root, constraint=None)

        options = dict(nb_steps=20, hyper_reduction=None)
        model = mor.train(free_beam, "beam", self.directory, space=mor.POD(translations="xyz"), **options)
        self.assertEqual(model.space.nb_coordinates, 3)

        trajectories = []
        for reduced in (False, True):
            root = Sofa.Core.Node("root")
            beam = free_beam(root)
            root.gravity.value = [3, -10, 5]
            if reduced:
                mor.apply(beam, self.directory)
            trajectories.append(simulate(root, beam, 100)[0])
        self.assertGreater(np.ptp(trajectories[0] - trajectories[0][0]), 1)
        np.testing.assert_allclose(trajectories[1], trajectories[0], atol=1e-8)

    def test_attached_object(self):
        with self.assertRaisesRegex(mor.ReductionError, "moves nodes fixed by"):
            mor.train(create_beam, "beam", self.directory, nb_steps=20, space=mor.POD(translations="y"))


class TestSteps(TrainingTestCase):
    """The two steps of the training, separately"""

    options = dict(excitation=swing, nb_steps=100)

    def read(self, names):
        contents = []
        for name in names:
            with open(os.path.join(self.directory, name), "rb") as file:
                contents.append(file.read())
        return contents

    def test_same_result_as_train(self):
        files = ("model.json", "model.npz")
        mor.train(create_beam, "beam", self.directory, **self.options)
        expected = self.read(files)
        mor.train_space(create_beam, "beam", self.directory, **self.options)
        self.assertIsNone(ReducedModel.load(self.directory).hyper_reduction)
        mor.train_hyper_reduction(create_beam, "beam", self.directory, **self.options)
        self.assertEqual(self.read(files), expected)

    def test_fit_again(self):
        first = mor.train(create_beam, "beam", self.directory, **self.options)
        fine = mor.fit_hyper_reduction(self.directory, mor.ElementSampling(tolerance=1e-8))
        coarse = mor.fit_hyper_reduction(self.directory, mor.ElementSampling(tolerance=0.5))
        np.testing.assert_array_equal(fine.space.modes, first.space.modes)
        self.assertLess(len(coarse.hyper_reduction.selections[0].indices),
                        len(fine.hyper_reduction.selections[0].indices))
        self.assertEqual(len(ReducedModel.load(self.directory).hyper_reduction.selections[0].indices),
                         len(coarse.hyper_reduction.selections[0].indices))

        with self.assertRaisesRegex(ValueError, "recorded for the method ElementSampling"):
            mor.fit_hyper_reduction(self.directory, StiffeningTraining())

        # The forces recorded with the previous modes cannot be used with the new ones
        larger = mor.fit_space(self.directory, mor.POD(tolerance=1e-6))
        self.assertGreater(larger.space.nb_coordinates, first.space.nb_coordinates)
        self.assertIsNone(ReducedModel.load(self.directory).hyper_reduction)
        with self.assertRaisesRegex(FileNotFoundError, "call train_hyper_reduction first"):
            mor.fit_hyper_reduction(self.directory)

    def test_existing_modes(self):
        free = [3 * i + d for i in range(NB_NODES) if i not in FIXED for d in range(3)]
        ReducedModel(LinearSpace(np.eye(3 * NB_NODES)[:, free])).save(self.directory)
        model = mor.train_hyper_reduction(create_beam, "beam", self.directory, **self.options)
        self.assertEqual(model.space.nb_coordinates, len(free))
        self.assertIsNotNone(model.hyper_reduction)


class CustomSpace(LinearSpace):
    """Has its own files, and asks for its Jacobian at each record, like a nonlinear space"""

    type_name = "custom_space"
    is_linear = False
    coordinates = []

    def jacobian(self, coordinates):
        self.coordinates.append(np.array(coordinates))
        return super().jacobian(coordinates)

    def save(self):
        description, arrays = super().save()
        return {**description, "option": 3}, arrays

    @classmethod
    def load(cls, description, arrays):
        assert description == {"option": 3}
        return super().load({}, arrays)


class CustomSpaceTraining(SpaceTraining):
    def fit(self, displacements):
        return CustomSpace(compute_modes(displacements, 1e-3))


class Stiffening(HyperReduction):
    """Multiply the forces by a factor"""

    type_name = "stiffening"

    def __init__(self, factor):
        self.factor = factor

    def check(self, node):
        if node.getObject("fem") is None:
            raise mor.ReductionError("no fem")

    def apply(self, node, reduced_node):
        assert reduced_node.getObject("solver") is not None
        node.fem.elementWeights.value = [self.factor] * NB_ELEMENTS

    def save(self):
        return {"factor": self.factor}, {}

    @classmethod
    def load(cls, description, arrays):
        return cls(**description)


class StiffeningTraining(HyperReductionTraining):
    def check(self, node):
        pass

    def record(self, node, jacobian):
        return {"shape": np.array(jacobian.shape)}

    def fit(self, records):
        assert records["shape"].shape == (10, 2)
        return Stiffening(2.0)


class TestOtherMethods(TrainingTestCase):
    """The methods can be defined outside the package"""

    def test_custom_methods(self):
        CustomSpace.coordinates.clear()
        model = mor.train(create_beam, "beam", self.directory, excitation=swing, nb_steps=100,
                              space=CustomSpaceTraining(), hyper_reduction=StiffeningTraining())
        # once in the checker, then for each record, with the current coordinates
        self.assertEqual(len(CustomSpace.coordinates), 11)
        self.assertEqual(CustomSpace.coordinates[1].shape, (model.space.nb_coordinates,))
        self.assertGreater(np.abs(CustomSpace.coordinates[1] - CustomSpace.coordinates[2]).max(), 0)

        loaded = ReducedModel.load(self.directory)
        self.assertIs(type(loaded.space), CustomSpace)
        self.assertEqual(loaded.hyper_reduction.factor, 2)

        soft = self.trajectory(self.directory, nb_steps=100, hyper_reduction=False)
        stiff = self.trajectory(self.directory, nb_steps=100)
        self.assertLess(self.relative_error(soft, self.trajectory(nb_steps=100)), 5e-3)
        self.assertLess(np.abs(stiff - stiff[0]).max(), 0.8 * np.abs(soft - soft[0]).max())

        with self.assertRaisesRegex(mor.ReductionError, "requires a linear reduced space"):
            self.trajectory(self.directory, constant_jacobians=True)


class TestExcitations(unittest.TestCase):
    def setUp(self):
        self.root = Sofa.Core.Node("root")
        self.root.dt = 0.1
        self.root.addObject("RequiredPlugin", pluginName=["Sofa.Component"])
        with self.root.addChild("object") as node:
            node.addObject("MechanicalObject", template="Vec3", name="state", position=[[1, 2, 3], [4, 5, 6]])
            node.addObject("UniformMass", name="mass", totalMass=1)
        self.node = node
        self.addCleanup(Sofa.Simulation.unload, self.root)

    def values(self, excitation, read, nb_steps):
        result = []
        for step in range(nb_steps):
            excitation(self.node, step * 0.1)
            result.append(read())
        return result

    def test_ramp(self):
        ramp = Ramp("mass", increment=2, maximum=5, steps_per_increment=2, data="totalMass")
        self.assertEqual(ramp.nb_steps, 6)
        self.assertEqual(self.values(ramp, lambda: self.node.mass.totalMass.value, 8), [2, 2, 4, 4, 5, 5, 5, 5])
        self.assertEqual(Ramp("mass", increment=0.1, maximum=0.3).nb_steps, 30)

    def test_circle(self):
        state = self.node.state
        Sofa.Simulation.initRoot(self.root)
        for path in ("state", "/object/state"):
            circle = Circle(path, radius=2, increment=np.pi / 2, steps_per_increment=1, plane="yz")
            self.assertEqual(circle.nb_steps, 4)
            moves = self.values(circle, lambda: state.position.value - state.rest_position.value, 4)
            for move, expected in zip(moves, ([0, -2, 2], [0, 0, 4], [0, 2, 2], [0, 0, 0])):
                np.testing.assert_allclose(move, [expected] * 2, atol=1e-12)

    def test_combinations(self):
        a, b = (Ramp("mass", increment=i, maximum=i) for i in (1, 2))
        self.assertEqual([c.excitations for c in all_combinations([a, b])], [(), (a,), (b,), (a, b)])

    def test_wrong(self):
        for path, data, message in (("nothing", "value", "no component 'nothing'"), ("no/mass", "value", "no component"),
                                    ("mass", "nothing", "no Data 'nothing'"), ("/object", "value", "exactly one Cable")):
            with self.assertRaisesRegex(mor.ReductionError, message):
                Ramp(path, 1, 1, data=data)(self.node, 0)
        for wrong in (lambda: Ramp("a", 1, -1), lambda: Circle("a", 1, plane="xx"), lambda: Circle("a", 1, increment=0)):
            with self.assertRaises(ValueError):
                wrong()


def create_contacts(root, mu=0.0, obstacle="triangle", obstacle_first=False, response="FrictionContactConstraint"):
    """A free beam falling on an obstacle, and another constraint: a point attached by a Lagrangian constraint"""
    beam = create_beam(root, correction="LinearSolverConstraintCorrection", constraint=None)
    beam.tip.removeObject(beam.tip.FixedLagrangianConstraint)
    root.gravity = [3, -10, 1]
    root.addObject("CollisionPipeline")
    root.addObject("BruteForceBroadPhase")
    root.addObject("BVHNarrowPhase")
    root.addObject("CollisionResponse", response=response, responseParams=f"mu={mu}")
    root.addObject("LocalMinDistance", alarmDistance=0.3, contactDistance=0.05, angleCone=0.01)

    with beam.addChild("collision") as collision:
        collision.addObject("MechanicalObject", template="Vec3", name="collision_state", position=beam.dofs.position.value)
        collision.addObject("PointCollisionModel", name="points", group=0)
        collision.addObject("IdentityMapping", input="@../dofs", output="@collision_state")

    def add_attached_point():
        with root.addChild("attached") as attached:
            attached.addObject("EulerImplicitIntegrationScheme")
            attached.addObject("SparseLDLSolver", template="CompressedRowSparseMatrixMat3x3")
            attached.addObject("MechanicalObject", template="Vec3", name="dofs", position=[[0, 9, 0]])
            attached.addObject("UniformMass", totalMass=1)
            attached.addObject("FixedLagrangianConstraint", indices=[0])
            attached.addObject("LinearSolverConstraintCorrection")

    def add_obstacle():
        with root.addChild("obstacle") as node:
            if obstacle == "triangle":
                node.addObject("MeshTopology", position=[[-50, -0.1, -60], [0, -0.1, 90], [70, -0.1, -40]], triangles=[[0, 1, 2]])
                node.addObject("MechanicalObject", template="Vec3")
                node.addObject("TriangleCollisionModel", simulated=False, moving=False, group=1)
            else:
                node.addObject("MechanicalObject", template="Vec3", position=[
                    [x, -0.1, z] for x in range(SHAPE[0]) for z in range(SHAPE[2])])
                node.addObject("PointCollisionModel", simulated=False, moving=False, group=1)

    # Before the beam: the other constraint has the first rows of the matrix
    root.removeChild(beam)
    add_attached_point()
    if obstacle_first:
        add_obstacle()
    root.addChild(beam)
    if not obstacle_first:
        add_obstacle()
    return beam


class TestContacts(TrainingTestCase):
    NB_STEPS = 30

    def run_contacts(self, model=None, apply_options={}, **scene_options):
        """Positions, and largest number of constraints"""
        root = Sofa.Core.Node("root")
        beam = create_contacts(root, **scene_options)
        if model is not None:
            mor.apply(beam, model, **apply_options)
        solver = root.BlockGaussSeidelConstraintSolver
        Sofa.Simulation.initRoot(root)
        nb_constraints = 0
        for _ in range(self.NB_STEPS):
            Sofa.Simulation.animate(root, root.dt.value)
            nb_constraints = max(nb_constraints, solver.currentNumConstraints.value)
        positions = beam.dofs.position.value.copy()
        attached = root.attached.dofs.position.value.copy()
        Sofa.Simulation.unload(root)
        np.testing.assert_allclose(attached, [[0, 9, 0]], atol=1e-6)
        return positions, nb_constraints

    def test_complete_basis(self):
        """With one mode per point, the contacts are not approximated"""
        model = ReducedModel(LinearSpace(np.eye(3 * NB_NODES)), contact_reduction=ContactModes(np.eye(NB_NODES)))
        options = [dict(mu=mu, obstacle=obstacle, obstacle_first=first)
                   for mu in (0.0, 0.4) for obstacle, first in (("triangle", False), ("points", False), ("points", True))]
        for scene in options:
            with self.subTest(**scene):
                reference, nb_constraints = self.run_contacts(**scene)
                self.assertGreater(nb_constraints, 3, "there must be contacts")
                reduced, nb_reduced = self.run_contacts(model, **scene)
                self.assertEqual(nb_reduced, nb_constraints)
                np.testing.assert_allclose(reduced, reference, atol=1e-5)

    def test_negligible_coefficients(self):
        """A mode almost null on the current contacts must not make the constraints singular"""
        modes = np.eye(NB_NODES)
        upper = [i for i in range(NB_NODES) if i // SHAPE[0] % SHAPE[1] == 1]
        modes[0, upper] = 1e-200  # the upper face never touches the obstacle
        for mu in (0.0, 0.4):
            with self.subTest(mu=mu):
                model = ReducedModel(LinearSpace(np.eye(3 * NB_NODES)), contact_reduction=ContactModes(modes))
                np.testing.assert_allclose(self.run_contacts(model, mu=mu)[0], self.run_contacts(mu=mu)[0], atol=1e-5)

    def test_training(self):
        for mu in (0.0, 0.4):
            with self.subTest(mu=mu):
                create_scene = functools.partial(create_contacts, mu=mu)
                model = mor.train(create_scene, "beam", self.directory, nb_steps=self.NB_STEPS, sampling_period=1,
                                  space=mor.POD(tolerance=1e-6), hyper_reduction=None,
                                  contact_reduction=mor.NonnegativeFactorization(tolerance=0.05))
                modes = model.contact_reduction.modes
                self.assertEqual(len(modes), NB_NODES)
                # The other nodes are on the upper face
                lower = [i for i in range(NB_NODES) if i // SHAPE[0] % SHAPE[1] == 0]
                self.assertEqual(np.count_nonzero(np.delete(modes, lower, axis=0)), 0)

                reference, nb_constraints = self.run_contacts(mu=mu)
                reduced, nb_reduced = self.run_contacts(self.directory, mu=mu)
                self.assertLess(nb_reduced, nb_constraints)
                np.testing.assert_allclose(reduced, reference, atol=0.02)

                # The contacts are not reduced
                _, nb_constraints_again = self.run_contacts(self.directory, dict(contact_reduction=False), mu=mu)
                self.assertEqual(nb_constraints_again, nb_constraints)

                # Again from the records, then without contact modes: the space has changed
                self.assertEqual(mor.fit_contact_reduction(self.directory, mor.NonnegativeFactorization(nb_modes=1))
                                 .contact_reduction.modes.shape, (NB_NODES, 1))
                mor.fit_space(self.directory)
                self.assertIsNone(ReducedModel.load(self.directory).contact_reduction)
                with self.assertRaisesRegex(FileNotFoundError, "train_contact_reduction"):
                    mor.fit_contact_reduction(self.directory)

    def test_refused(self):
        def refused(message, change=lambda beam: None, nb_points=NB_NODES, **scene_options):
            root = Sofa.Core.Node("root")
            beam = create_contacts(root, **scene_options)
            change(beam)
            before = [c.getPathName() for c in beam.objects]
            model = ReducedModel(LinearSpace(np.eye(3 * NB_NODES)), contact_reduction=ContactModes(np.eye(nb_points)))
            with self.assertRaisesRegex(mor.ReductionError, message):
                mor.apply(beam, model)
            self.assertEqual([c.getPathName() for c in beam.objects], before)

        refused("not StickContactConstraint", response="StickContactConstraint")
        refused("exactly one collision model", lambda beam: beam.collision.addObject("LineCollisionModel"))
        refused("exactly one collision model", lambda beam: beam.collision.removeObject(beam.collision.points))

        def collide_with_itself(beam):
            beam.collision.points.selfCollision = True
        refused("self-collisions", collide_with_itself)

        # The number of points is known only after the initialization
        root = Sofa.Core.Node("root")
        beam = create_contacts(root)
        mor.apply(beam, ReducedModel(LinearSpace(np.eye(3 * NB_NODES)), contact_reduction=ContactModes(np.eye(7))))
        Sofa.Simulation.initRoot(root)
        self.assertRegex(beam.space_checker.problem, "computed for 7 collision points")
        Sofa.Simulation.unload(root)

    def test_obstacle_response(self):
        """SOFA ignores the contact modes if the obstacle has its own response: there must be a warning"""
        response = "FrictionContactConstraint?mu=0.2"
        # Fewer modes than contacts: the number of constraints shows if they are used
        model = ReducedModel(LinearSpace(np.eye(3 * NB_NODES)), contact_reduction=ContactModes(np.ones((NB_NODES, 1))))
        for obstacle_response, group, reduced, warned in (("", 1, True, False), (response, 1, False, True),
                                                          (response, 0, None, False),  # same group: no contact
                                                          ("MORFrictionContact?mu=0.2", 1, False, False)):
            with self.subTest(response=obstacle_response, group=group):
                root = Sofa.Core.Node("root")
                beam = create_contacts(root)
                # Created after the reduction: the scene must be checked once it is complete
                mor.apply(beam, model)
                root.obstacle.TriangleCollisionModel.contactResponse = obstacle_response
                root.obstacle.TriangleCollisionModel.group.value = [group]
                Sofa.Simulation.initRoot(root)
                self.assertIsNone(beam.space_checker.problem)
                warning = beam.space_checker.warning
                if warned:
                    self.assertIn("/obstacle/TriangleCollisionModel (FrictionContactConstraint?mu=0.2)", warning)
                else:
                    self.assertIsNone(warning)
                nb_constraints = 0
                for _ in range(self.NB_STEPS):
                    Sofa.Simulation.animate(root, root.dt.value)
                    nb_constraints = max(nb_constraints, root.BlockGaussSeidelConstraintSolver.currentNumConstraints.value)
                Sofa.Simulation.unload(root)
                # 3 of them for the attached point
                if reduced is None:
                    self.assertEqual(nb_constraints, 3)
                elif reduced:
                    self.assertEqual(nb_constraints, 4)
                else:
                    self.assertGreater(nb_constraints, 4)

    def test_algorithms(self):
        # 4 distributions of forces on 6 points, combinations of 2 modes
        exact = np.array([[1, 2, 0, 0, 1, 0], [0, 0, 3, 1, 1, 0]], dtype=float).T
        forces = exact @ np.array([[1, 0, 2, 1], [0, 1, 1, 3]])
        for options in (dict(tolerance=1e-3), dict(nb_modes=2)):
            modes, error = compute_contact_modes(forces, **options)
            self.assertEqual(modes.shape, (6, 2))
            self.assertGreaterEqual(modes.min(), 0)
            self.assertLess(error, 1e-3)
        with self.assertRaisesRegex(ValueError, "can only give 4"):
            compute_contact_modes(forces, nb_modes=5)
        for wrong in (dict(nb_modes=0), dict(nb_modes=1, tolerance=0.1)):
            with self.assertRaises(ValueError):
                mor.NonnegativeFactorization(**wrong)
        with self.assertRaisesRegex(ValueError, "no contact"):
            mor.NonnegativeFactorization().fit({"forces": np.zeros((0, 6))})
        with self.assertRaisesRegex(ValueError, "nonnegative"):
            ContactModes(-np.eye(2))

        # The constraint 0 is on another object. The point 2 has two contacts
        matrix = np.zeros((4, 9))
        matrix[1, 1] = matrix[2, 7] = matrix[3, 6] = 1
        matrix = scipy.sparse.csr_matrix(matrix)
        np.testing.assert_allclose(normal_forces(matrix, np.array([9., 1, 2, 3]), 3, False), [1, 0, 5])
        np.testing.assert_allclose(normal_forces(matrix, np.array([9., 1, 2, 3]), 3, True), [1, 0, 0])


class TestAlgorithms(unittest.TestCase):
    def test_modes(self):
        random = np.random.default_rng(0)
        snapshots = random.normal(size=(60, 8)) * 10.0**-np.arange(8) @ random.normal(size=(8, 30))
        for tolerance in (1e-1, 1e-3, 1e-5):
            modes = compute_modes(snapshots, tolerance)

            def error(basis):
                return np.linalg.norm(snapshots - basis @ (basis.T @ snapshots)) / np.linalg.norm(snapshots)
            self.assertLessEqual(error(modes), tolerance)
            self.assertGreater(error(modes[:, :-1]), tolerance)

        for nb_modes in (1, 5, 8):
            modes = mor.POD(nb_modes=nb_modes).fit(snapshots).modes
            np.testing.assert_array_equal(modes, compute_modes(snapshots, 1e-14)[:, :nb_modes])
        self.assertEqual(mor.POD(nb_modes=2, translations="xy").fit(snapshots).nb_coordinates, 4)
        with self.assertRaisesRegex(ValueError, "9 modes are requested, but .* only contain 8"):
            mor.POD(nb_modes=9).fit(snapshots)
        with self.assertRaisesRegex(ValueError, "at least 1"):
            mor.POD(nb_modes=0)
        with self.assertRaisesRegex(ValueError, "either the tolerance or the number of modes"):
            mor.POD(tolerance=1e-3, nb_modes=2)
        np.testing.assert_array_equal(mor.POD().fit(snapshots).modes, compute_modes(snapshots, 1e-3))

    def test_select_elements(self):
        contributions = np.random.default_rng(0).normal(size=(10, 200)) + 0.5
        target = contributions.sum(axis=1)
        for tolerance in (1e-1, 1e-6):
            indices, weights = select_elements(contributions, tolerance)
            self.assertLessEqual(len(indices), 10)
            self.assertGreater(weights.min(), 0)
            error = np.linalg.norm(contributions[:, indices] @ weights - target) / np.linalg.norm(target)
            self.assertLessEqual(error, tolerance)

    def test_updated_decomposition(self):
        """The decomposition updated when columns are added and removed solves the same problem as from scratch"""
        random = np.random.default_rng(0)
        matrix, target = random.normal(size=(120, 100)), random.normal(size=120)
        columns = _SelectedColumns(matrix, target)
        for index in range(80):  # More than the initial capacity
            self.assertTrue(columns.add(index))
        for position in (79, 40, 0, 12):  # The last one, the first one, and others
            columns.remove(position)
        self.assertTrue(columns.add(90))
        self.assertEqual(columns.indices, [i for i in range(80) if i not in (0, 13, 40, 79)] + [90])
        weights = columns.solve()
        expected = np.linalg.lstsq(matrix[:, columns.indices], target, rcond=None)[0]
        np.testing.assert_allclose(weights, expected, atol=1e-12)
        np.testing.assert_allclose(columns.residual(weights), target - matrix[:, columns.indices] @ weights, atol=1e-12)

        matrix[:, 95] = matrix[:, 5] - 2 * matrix[:, 90]
        self.assertFalse(columns.add(95))
        self.assertEqual(columns.indices[-1], 90)

    def test_unreachable_tolerance(self):
        contributions = np.random.default_rng(0).normal(size=(10, 200)) + 0.5
        with self.assertRaisesRegex(ValueError, "No selection of elements reaches the tolerance"):
            select_elements(contributions, 0)

    def test_negligible_forces(self):
        contributions = np.random.default_rng(0).normal(size=(10, 20)) + 0.5
        sampling = mor.ElementSampling()
        for negligible in (np.zeros((10, 5)), 1e-16 * contributions):
            for records in ({"fem": contributions, "springs": negligible}, {"springs": negligible, "fem": contributions}):
                selection, = sampling.fit(sampling.compress(records)).selections
                self.assertEqual(selection.force_field, "fem")
        # Small forces are not negligible
        self.assertEqual(len(sampling.fit({"fem": contributions, "springs": 1e-6 * contributions}).selections), 2)
        with self.assertRaisesRegex(ValueError, "no force during the training"):
            sampling.fit({"fem": np.zeros((10, 20))})

    def test_compressed_records(self):
        """The QR compression of the records gives the same selection of elements"""
        random = np.random.default_rng(0)
        records = {"fem": random.normal(size=(30, 4, 20)) + 0.5}
        sampling = mor.ElementSampling(tolerance=1e-3)
        compressed = sampling.compress(records)
        self.assertEqual(compressed["fem"].shape, (20, 20))
        # Compressed again with other records, as during the training
        twice = sampling.compress({"fem": np.concatenate([sampling.compress({"fem": records["fem"][:10]})["fem"],
                                                          sampling.compress({"fem": records["fem"][10:]})["fem"]])})
        expected = sampling.fit(records).selections[0]
        for result in (sampling.fit(compressed), sampling.fit(twice)):
            selection, = result.selections
            np.testing.assert_array_equal(selection.indices, expected.indices)
            np.testing.assert_allclose(selection.weights, expected.weights, rtol=1e-10)

    def test_project_element_forces(self):
        random = np.random.default_rng(0)
        elements = np.array([[0, 1, 2], [4, 2, 1]])
        forces, modes = random.normal(size=(2, 9)), random.normal(size=(15, 4))
        assembled = np.zeros((2, 5, 3))
        for e, element in enumerate(elements):
            assembled[e, element] = forces[e].reshape(3, 3)
        np.testing.assert_allclose(project_element_forces(forces, elements, modes), modes.T @ assembled.reshape(2, 15).T)


class TestModel(unittest.TestCase):
    def test_saved_parts(self):
        modes = np.random.default_rng(0).normal(size=(6, 2))
        selections = [ElementSelection([3, 1], [0.5, 2], "a/b"), ElementSelection([0], [1], None)]
        with tempfile.TemporaryDirectory() as directory:
            for hyper_reduction in (WeightedElements(selections), ReducedStiffness(["fem"], np.eye(2)), None):
                ReducedModel(LinearSpace(modes), hyper_reduction).save(directory)
                self.assertEqual(sorted(os.listdir(directory)), ["model.json", "model.npz"])
                loaded = ReducedModel.load(directory)
                np.testing.assert_array_equal(loaded.space.modes, modes)
                if isinstance(hyper_reduction, WeightedElements):
                    for selection, expected in zip(loaded.hyper_reduction.selections, selections, strict=True):
                        self.assertEqual(selection.force_field, expected.force_field)
                        np.testing.assert_array_equal(selection.indices, expected.indices)
                        np.testing.assert_array_equal(selection.weights, expected.weights)
                elif hyper_reduction is not None:
                    self.assertEqual(loaded.hyper_reduction.force_fields, ["fem"])
                    np.testing.assert_array_equal(loaded.hyper_reduction.stiffness, np.eye(2))
                else:
                    self.assertIsNone(loaded.hyper_reduction)

    def test_unsupported_version(self):
        with tempfile.TemporaryDirectory() as directory:
            with open(os.path.join(directory, "model.json"), "w") as file:
                file.write('{"version": 0, "space": {"type": "linear"}, "hyper_reduction": null}')
            with self.assertRaisesRegex(ValueError, "version 0 of the format is not supported"):
                ReducedModel.load(directory)

    def test_invalid(self):
        for modes in (np.zeros((4, 1)), np.zeros(3), np.zeros((3, 0)), np.full((3, 1), np.nan)):
            with self.assertRaises(ValueError):
                LinearSpace(modes)
        for indices, weights in (([], []), ([0, 1], [1]), ([0, 0], [1, 1]), ([-1], [1]), ([0], [-1])):
            with self.assertRaises(ValueError):
                ElementSelection(indices, weights)

    def test_unknown_type(self):
        with tempfile.TemporaryDirectory() as directory:
            ReducedModel(LinearSpace(np.ones((3, 1)))).save(directory)
            path = os.path.join(directory, "model.json")
            with open(path) as file:
                description = file.read()
            with open(path, "w") as file:
                file.write(description.replace('"linear"', '"neural_network"'))
            with self.assertRaisesRegex(ValueError, "Unknown ReducedSpace 'neural_network'"):
                ReducedModel.load(directory)


if __name__ == "__main__":
    unittest.main()
