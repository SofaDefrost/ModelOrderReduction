/******************************************************************************
*            Model Order Reduction plugin for SOFA                            *
*                         version 1.0                                         *
*                       Copyright © Inria                                     *
*                       All rights reserved                                   *
*                       2026                                                  *
*                                                                             *
* This software is under the GNU General Public License v2 (GPLv2)            *
*            https://www.gnu.org/licenses/licenses.en.html                    *
*                                                                             *
*                                                                             *
*                                                                             *
*                                                                           *
*                                                                             *
* Contact information: https://project.inria.fr/modelorderreduction/contact   *
******************************************************************************/
#define SOFA_MODELORDERREDUCTION_REDUCEDSTIFFNESSFORCEFIELD_CPP
#include <ModelOrderReduction/component/forcefield/ReducedStiffnessForceField.h>
#include <sofa/core/ObjectFactory.h>
#include <sofa/core/behavior/BaseLocalForceFieldMatrix.h>
#include <sofa/core/behavior/ForceField.inl>
#include <sofa/defaulttype/VecTypes.h>
#include <Eigen/Dense>

namespace sofa::component::forcefield
{

namespace
{
template<class Real>
using RowMajorMap = Eigen::Map<const Eigen::Matrix<Real, Eigen::Dynamic, Eigen::Dynamic, Eigen::RowMajor> >;
}

template<class DataTypes>
ReducedStiffnessForceField<DataTypes>::ReducedStiffnessForceField()
    : d_stiffness(initData(&d_stiffness, "stiffness",
        "Stiffness matrix, row by row: (number of reduced coordinates)^2 values. It is symmetric positive semi-definite"))
{
}

template<class DataTypes>
sofa::Size ReducedStiffnessForceField<DataTypes>::validSize() const
{
    if (!this->mstate)
    {
        return 0;
    }
    const auto size = static_cast<sofa::Size>(this->mstate->getSize() * DataTypes::deriv_total_size);
    return d_stiffness.getValue().size() == size * size ? size : 0;
}

template<class DataTypes>
void ReducedStiffnessForceField<DataTypes>::init()
{
    core::behavior::ForceField<DataTypes>::init();
    if (this->d_componentState.getValue() == core::objectmodel::ComponentState::Invalid)
    {
        return;
    }
    if (validSize() == 0)
    {
        const auto size = this->mstate ? this->mstate->getSize() * DataTypes::deriv_total_size : 0;
        msg_error() << "The stiffness must contain " << size * size << " values (" << size
                    << " squared, the number of degrees of freedom), not " << d_stiffness.getValue().size();
        this->d_componentState.setValue(core::objectmodel::ComponentState::Invalid);
        return;
    }
    this->d_componentState.setValue(core::objectmodel::ComponentState::Valid);
}

template<class DataTypes>
void ReducedStiffnessForceField<DataTypes>::addForce(const core::MechanicalParams* /*mparams*/, DataVecDeriv& f,
                                                     const DataVecCoord& x, const DataVecDeriv& /*v*/)
{
    const auto size = validSize();
    if (this->d_componentState.getValue() != core::objectmodel::ComponentState::Valid || size == 0)
    {
        return;
    }
    static_assert(sizeof(Coord) == DataTypes::coord_total_size * sizeof(Real) && sizeof(Deriv) == DataTypes::deriv_total_size * sizeof(Real));
    auto forces = sofa::helper::getWriteAccessor(f);
    const auto& positions = x.getValue();
    const RowMajorMap<Real> K(d_stiffness.getValue().data(), size, size);
    Eigen::Map<Eigen::Matrix<Real, Eigen::Dynamic, 1> >(reinterpret_cast<Real*>(forces.wref().data()), size) -=
        K * Eigen::Map<const Eigen::Matrix<Real, Eigen::Dynamic, 1> >(reinterpret_cast<const Real*>(positions.data()), size);
}

template<class DataTypes>
void ReducedStiffnessForceField<DataTypes>::addDForce(const core::MechanicalParams* mparams, DataVecDeriv& df,
                                                      const DataVecDeriv& dx)
{
    const auto size = validSize();
    if (this->d_componentState.getValue() != core::objectmodel::ComponentState::Valid || size == 0)
    {
        return;
    }
    const auto kFactor = static_cast<Real>(sofa::core::mechanicalparams::kFactorIncludingRayleighDamping(
        mparams, this->rayleighStiffness.getValue()));
    auto forces = sofa::helper::getWriteAccessor(df);
    const RowMajorMap<Real> K(d_stiffness.getValue().data(), size, size);
    Eigen::Map<Eigen::Matrix<Real, Eigen::Dynamic, 1> >(reinterpret_cast<Real*>(forces.wref().data()), size) -=
        kFactor * (K * Eigen::Map<const Eigen::Matrix<Real, Eigen::Dynamic, 1> >(reinterpret_cast<const Real*>(dx.getValue().data()), size));
}

template<class DataTypes>
void ReducedStiffnessForceField<DataTypes>::buildStiffnessMatrix(core::behavior::StiffnessMatrix* matrix)
{
    const auto size = validSize();
    if (this->d_componentState.getValue() != core::objectmodel::ComponentState::Valid || size == 0)
    {
        return;
    }
    auto dfdx = matrix->getForceDerivativeIn(this->mstate).withRespectToPositionsIn(this->mstate);
    const auto& K = d_stiffness.getValue();
    for (sofa::Index i = 0; i < size; ++i)
    {
        for (sofa::Index j = 0; j < size; ++j)
        {
            if (const Real value = K[i * size + j]; value != 0)
            {
                dfdx(i, j) += -value;
            }
        }
    }
}

template<class DataTypes>
void ReducedStiffnessForceField<DataTypes>::buildDampingMatrix(core::behavior::DampingMatrix* /*matrix*/)
{
    // no damping
}

template<class DataTypes>
SReal ReducedStiffnessForceField<DataTypes>::getPotentialEnergy(const core::MechanicalParams* /*mparams*/,
                                                                const DataVecCoord& x) const
{
    const auto size = validSize();
    if (size == 0)
    {
        return 0;
    }
    const RowMajorMap<Real> K(d_stiffness.getValue().data(), size, size);
    const Eigen::Map<const Eigen::Matrix<Real, Eigen::Dynamic, 1> > q(reinterpret_cast<const Real*>(x.getValue().data()), size);
    return static_cast<SReal>(0.5 * q.dot(K * q));
}

void registerReducedStiffnessForceField(sofa::core::ObjectFactory* factory)
{
    factory->registerObjects(sofa::core::ObjectRegistrationData(
        "Linear elastic forces in reduced coordinates, with a constant stiffness: f = -K q")
        .add< ReducedStiffnessForceField<defaulttype::Vec1Types> >(true));
}

template class SOFA_MODELORDERREDUCTION_API ReducedStiffnessForceField<defaulttype::Vec1Types>;

}
