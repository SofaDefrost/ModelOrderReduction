"""Transformation of a scene into its reduced version"""
import numpy as np
import Sofa
import SofaRuntime

from .model import ReducedModel, ReductionError

REDUCED_SUFFIX = "_reduced"

# Zero displacement constraints. They are removed, because the reduced space already satisfies them.
FIXED_CONSTRAINTS = ("FixedProjectiveConstraint", "PartialFixedProjectiveConstraint")

# Linear solvers chosen when the matrix is not symmetric
ASYMMETRIC_SOLVERS = ("EigenSparseLU", "EigenSparseQR", "SparseLUSolver", "SVDLinearSolver")


def apply(node, model, hyper_reduction=True, constant_jacobians=False, contact_reduction=True):
    """
    Reduce a deformable object. To be called at the end of createScene, before the initialization.

    The node is moved under a new node containing the reduced coordinates, the integration scheme and the
    linear solver. Everything else is kept: the mapped nodes (actuators, collision, visual...) follow.
    The path of the node changes: python variables remain valid, but not `root.<node>`.

    :param node: Node containing the mechanical state, the integration scheme and the force fields
    :param model: ReducedModel, or the directory containing it
    :param hyper_reduction: Use the approximation of the forces contained in the model, if any
    :param constant_jacobians: Faster assembly, but valid only if all the mappings under the node are linear,
        and if the sparsity pattern of the stiffness matrices on the node never changes. The Lagrangian contacts
        (FreeMotionAnimationLoop) are compatible, but not the penalty contacts, which add stiffness
    :param contact_reduction: Use the approximation of the contact forces contained in the model, if any
    :return: The new node
    """
    if not isinstance(model, ReducedModel):
        model = ReducedModel.load(model)
    space = model.space
    approximation = model.hyper_reduction if hyper_reduction else None
    contacts = model.contact_reduction if contact_reduction else None

    # The size is not always known before the initialization. _SpaceChecker checks it again afterwards.
    # Everything that can fail comes first, so that the scene is not left half transformed
    components = _Components(node)
    space.check(node)
    if approximation is not None:
        approximation.check(node)
    if contacts is not None:
        contacts.check(node)
    if constant_jacobians and not space.is_linear:
        raise ReductionError("constant_jacobians requires a linear reduced space")
    _check_links(node)
    nb_nodes = len(components.state.position.value)
    if nb_nodes > 1 and nb_nodes != space.nb_nodes:
        raise ReductionError(_size_message(space, components.state, nb_nodes))

    parent = components.parent
    name = node.name.value
    siblings = list(parent.children)
    following = siblings[[s.name.value for s in siblings].index(name) + 1:]

    for component in components.replaced:
        node.removeObject(component)

    with parent.addChild(name + REDUCED_SUFFIX) as reduced:
        plugins = ["ModelOrderReduction", "Sofa.Component.LinearSolver.Direct", "Sofa.Component.LinearSystem",
                   "Sofa.Component.StateContainer"]
        if components.corrections:
            plugins.append("Sofa.Component.Constraint.Lagrangian.Correction")
        reduced.addObject("RequiredPlugin", name="mor_plugins", pluginName=plugins)

        reduced.addObject(components.scheme)
        system = reduced.addObject("MatrixLinearSystem", template="CompressedRowSparseMatrixd", name="system")
        solver = reduced.addObject(_solver_type(components.replaced), template="CompressedRowSparseMatrixd", name="solver",
                                   linearSystem=system.getLinkPath())
        _set_link(components.scheme, "linearSolver", solver)
        reduced_state = reduced.addObject("MechanicalObject", template="Vec1", name="reduced_state",
                                          position=[[0.0]] * space.nb_coordinates)

        parent.removeChild(node)
        reduced.addChild(node)

        for correction in components.corrections:
            reduced.addObject(correction.getClassName(), **_correction_parameters(correction),
                              linearSolver=solver.getLinkPath())

    space.add_mapping(node, reduced_state, components.state)
    # The matrices of the node are projected into the reduced space with dense products: the modes are dense
    state_path = components.state.getLinkPath()
    node.addObject("ReducedMatrixProjectionMethod", template="CompressedRowSparseMatrixd", name="matrix_projection",
                   areJacobiansConstant=constant_jacobians, mechanicalStates=f"{state_path} {state_path}")
    if approximation is not None:
        approximation.apply(node, reduced)
    if contacts is not None:
        contacts.apply(node, reduced)
    node.addObject(_SpaceChecker(name="space_checker", space=space, state=components.state,
                                 constraints=components.constraints, contacts=contacts))

    # The initialization follows the order of the nodes: the reduced node takes the place of the original one
    for sibling in following:
        parent.removeChild(sibling)
        parent.addChild(sibling)

    return reduced


def _solver_type(original_solvers):
    """The symmetry of the matrix is preserved by the reduction, but SparseLDLSolver reads only one half of it"""
    if any(solver.getClassName() in ASYMMETRIC_SOLVERS for solver in original_solvers):
        return "EigenSparseLU"
    return "SparseLDLSolver"


class _Components:
    """Components of the node involved in the transformation"""

    def __init__(self, node):
        path = node.getPathName()
        if node.isInitialized():
            raise ReductionError(f"{path} is already initialized: the reduction must be applied in createScene")
        parents = list(node.parents)
        if len(parents) != 1:
            raise ReductionError(f"{path} must have exactly one parent node, but it has {len(parents)}")
        self.parent = parents[0]

        self.state = node.getMechanicalState()
        if self.state is None or self.state.getTemplateName() != "Vec3d":
            raise ReductionError(f"{path} must contain a MechanicalObject with the template Vec3")

        schemes, self.replaced, self.corrections, self.constraints = [], [], [], []
        for component in node.objects:
            class_name = component.getClassName()
            categories = SofaRuntime.getCategories(class_name)
            if "Mapping" in categories:
                raise ReductionError(f"{path} is mapped ({class_name}): reduce the node containing "
                                     "the independent degrees of freedom")
            if "IntegrationScheme" in categories:
                schemes.append(component)
            elif class_name in ("LinearSolverConstraintCorrection", "GenericConstraintCorrection"):
                self.corrections.append(component)
            elif class_name.endswith("ConstraintCorrection"):
                raise ReductionError(f"{class_name} is not supported in a reduced model: "
                                     "use LinearSolverConstraintCorrection instead")
            elif class_name in FIXED_CONSTRAINTS:
                self.constraints.append(component)
            elif "ProjectiveConstraintSet" in categories:
                raise ReductionError(f"{class_name} ({component.name.value}) is not supported in a reduced model: "
                                     "only zero displacements are")
            elif "LinearSolver" in categories or "LinearSystem" in categories:
                self.replaced.append(component)

        if len(schemes) != 1:
            raise ReductionError(f"{path} must contain exactly one integration scheme, but it has {len(schemes)}. "
                                 "Several objects sharing an integration scheme cannot be reduced")
        self.scheme = schemes[0]
        self.replaced += [self.scheme, *self.corrections, *self.constraints]


def _check_links(node):
    """The links already resolved follow the node when it is moved, but not the paths still to be resolved"""
    name = node.name.value
    inside = node.getPathName()

    def visit(current, depth):
        for component in current.objects:
            for link in component.getLinks():
                for index in range(link.getSize()):
                    path = link.getLinkedPath(index)
                    if not path or link.getLinkedBase(index) is not None:
                        continue
                    nodes = path.lstrip("@").split("/")
                    if depth is None:
                        broken = name in nodes
                    else:
                        broken = path.startswith("@/") or nodes.count("..") > depth
                    if broken:
                        raise ReductionError(
                            f"{component.getPathName()}: the target of the link {link.getName()}='{path}' does not "
                            f"exist yet, and the path will be wrong once {inside} is moved. Create the target before")
        for child in current.children:
            child_is_inside = depth is not None or child.getPathName() == inside
            visit(child, (0 if depth is None else depth + 1) if child_is_inside else None)

    visit(node.getRoot(), None)


def _set_link(component, name, target):
    link = component.findLink(name)
    if link is not None:
        link.setLinkedBase(target)


def _correction_parameters(correction):
    """The corrections are recreated, because their template depends on the mechanical state"""
    parameters = {"name": correction.name.value}
    for name in ("wire_optimization", "regularizationTerm"):
        data = correction.findData(name)
        if data is not None:
            parameters[name] = data.value
    return parameters


def _size_message(space, state, nb_nodes):
    return (f"The reduced model has been computed for {space.nb_nodes} nodes, "
            f"but {state.getPathName()} has {nb_nodes} nodes")


class _SpaceChecker(Sofa.Core.Controller):
    """
    Check, once everything is initialized, that the reduced model has been computed for this object.

    SOFA does not propagate the exceptions raised in an event, so the problem is reported as an error message.
    """

    def __init__(self, *args, space, state, constraints, contacts, **kwargs):
        Sofa.Core.Controller.__init__(self, *args, **kwargs)
        self.space = space
        self.state = state
        # These components are no longer in the scene, but their Data are still connected to it
        self.constraints = constraints
        self.contacts = contacts
        self.problem = None
        self.warning = None

    def onSimulationInitDoneEvent(self, event):
        self.problem = self.find_problem()
        if self.problem:
            Sofa.msg_error(self, f"{self.problem}. The results of the simulation are wrong")
        elif self.contacts is not None:
            self.warning = self.contacts.find_warning(self.getContext())
            if self.warning:
                Sofa.msg_warning(self, self.warning)

    def find_problem(self):
        nb_nodes = len(self.state.position.value)
        if nb_nodes != self.space.nb_nodes:
            return _size_message(self.space, self.state, nb_nodes)

        jacobian = self.space.jacobian(np.zeros(self.space.nb_coordinates)).reshape(nb_nodes, 3, -1)
        tolerance = 1e-5 * np.abs(jacobian).max()
        for constraint in self.constraints:
            directions = constraint.findData("fixedDirections")
            directions = [True] * 3 if directions is None else [bool(d) for d in directions.value]
            fix_all = constraint.findData("fixAll")
            fixed = jacobian
            if fix_all is None or not fix_all.value:
                fixed = jacobian[np.asarray(constraint.indices.value, dtype=int)]
            if np.abs(fixed[:, directions]).max(initial=0) > tolerance:
                return (f"The reduced space moves nodes fixed by {constraint.name.value}: the reduced model "
                        "has been computed with other boundary conditions")
        if self.contacts is not None:
            return self.contacts.find_problem(self.getContext())
        return None
