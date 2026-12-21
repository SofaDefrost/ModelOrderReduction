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
#pragma once
#include <ModelOrderReduction/config.h>

#include <sofa/core/behavior/ForceField.h>
#include <sofa/type/vector.h>

namespace sofa::component::forcefield
{

/**
 * Linear elastic forces in reduced coordinates: f = -K q, with a constant stiffness K.
 *
 * It replaces linear force fields (e.g. finite elements with small displacements), whose reduced stiffness
 * K = J^T K_full J is computed once: no element is computed during the simulation. The reduced coordinates are null in
 * the rest position.
 */
template<class DataTypes>
class ReducedStiffnessForceField : public core::behavior::ForceField<DataTypes>
{
public:
    SOFA_CLASS(SOFA_TEMPLATE(ReducedStiffnessForceField, DataTypes), SOFA_TEMPLATE(core::behavior::ForceField, DataTypes));

    using Real = typename DataTypes::Real;
    using Coord = typename DataTypes::Coord;
    using Deriv = typename DataTypes::Deriv;
    using DataVecCoord = core::objectmodel::Data<typename DataTypes::VecCoord>;
    using DataVecDeriv = core::objectmodel::Data<typename DataTypes::VecDeriv>;

    /// Stiffness matrix, row by row: (number of reduced coordinates)^2 values. It is symmetric positive semi-definite
    Data<sofa::type::vector<Real> > d_stiffness;

    void init() override;

    void addForce(const core::MechanicalParams* mparams, DataVecDeriv& f, const DataVecCoord& x, const DataVecDeriv& v) override;
    void addDForce(const core::MechanicalParams* mparams, DataVecDeriv& df, const DataVecDeriv& dx) override;
    void buildStiffnessMatrix(core::behavior::StiffnessMatrix* matrix) override;
    void buildDampingMatrix(core::behavior::DampingMatrix* matrix) override;
    SReal getPotentialEnergy(const core::MechanicalParams* mparams, const DataVecCoord& x) const override;

protected:
    ReducedStiffnessForceField();

    /// Number of scalar degrees of freedom of the state, or 0 if the stiffness does not match it
    sofa::Size validSize() const;
};

#if !defined(SOFA_MODELORDERREDUCTION_REDUCEDSTIFFNESSFORCEFIELD_CPP)
extern template class SOFA_MODELORDERREDUCTION_API ReducedStiffnessForceField<defaulttype::Vec1Types>;
#endif

}
