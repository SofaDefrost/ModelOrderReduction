"""What is expected from the training of each part of a reduced model"""
from abc import ABC, abstractmethod


class SpaceTraining(ABC):
    @abstractmethod
    def fit(self, displacements):
        """
        :param displacements: Displacements from the rest position: 3 rows per node, one column per record
        :return: A ReducedSpace
        """


class _ReducedSceneTraining(ABC):
    """
    The records are done in a simulation where the node is mapped from the reduced coordinates.

    The same object may be used for several trainings: the records must not be stored in it.
    """

    @abstractmethod
    def check(self, node):
        """Raise a ReductionError if the scene is not supported. Called before any simulation"""

    def prepare(self, node):
        """Called after check, in each simulation, before the reduction of the node. It may transform the scene"""

    @abstractmethod
    def fit(self, records):
        """
        :param records: Dictionary of the arrays returned by record, with one more dimension, the first one: the
            index of the record. Or the result of compress
        :return: The trained part of the model: a HyperReduction or a ContactReduction
        """

    def compress(self, records):
        """
        Make the records smaller, without changing the result of fit. Called during the simulations, to limit the
        memory, then before the records are saved.

        :param records: Dictionary of arrays, given to fit
        :return: Dictionary of arrays, given to fit instead of the records. The results of several calls are
            concatenated along their first axis, and compressed again
        """
        return records


class HyperReductionTraining(_ReducedSceneTraining):
    """All the forces are computed in the simulation of the training"""

    #: False if the records do not depend on the motion: a single time step is simulated, without excitation
    needs_motion = True

    @abstractmethod
    def record(self, node, jacobian):
        """
        Called regularly during the simulation.

        :param node: Node containing the force fields
        :param jacobian: Jacobian of the ReducedSpace for the current reduced coordinates
        :return: Dictionary of NumPy arrays. The names and the shapes must always be the same
        """


class ContactReductionTraining(_ReducedSceneTraining):
    """The simulation of the training uses the hyper-reduction of the model, if it has one"""

    @abstractmethod
    def record(self, node):
        """
        Called regularly during the simulation.

        :param node: Node which has been reduced. The collision models are under it
        :return: Dictionary of NumPy arrays. The names and the shapes must always be the same
        """
