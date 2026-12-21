/******************************************************************************
*       SOFA, Simulation Open-Framework Architecture, development version     *
*                (c) 2006-2019 INRIA, USTL, UJF, CNRS, MGH                    *
*                                                                             *
* This program is free software; you can redistribute it and/or modify it     *
* under the terms of the GNU Lesser General Public License as published by    *
* the Free Software Foundation; either version 2.1 of the License, or (at     *
* your option) any later version.                                             *
*                                                                             *
* This program is distributed in the hope that it will be useful, but WITHOUT *
* ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or       *
* FITNESS FOR A PARTICULAR PURPOSE. See the GNU Lesser General Public License *
* for more details.                                                           *
*                                                                             *
* You should have received a copy of the GNU Lesser General Public License    *
* along with this program. If not, see <http://www.gnu.org/licenses/>.        *
*******************************************************************************
* Authors: The SOFA Team and external contributors (see Authors.txt)          *
*                                                                             *
* Contact information: contact@sofa-framework.org                             *
******************************************************************************/
#ifndef MOR_MORUNILATERALINTERACTIONCONSTRAINT_H
#define MOR_MORUNILATERALINTERACTIONCONSTRAINT_H

#include <sofa/core/behavior/PairInteractionConstraint.h>
#include <sofa/core/behavior/MechanicalState.h>
#include <sofa/defaulttype/VecTypes.h>
#include <iostream>
#include <map>
#include <deque>
#include <sofa/component/constraint/lagrangian/model/UnilateralLagrangianConstraint.h>
#include <Eigen/Dense>

namespace sofa::component::constraint::lagrangian::model
{
/**
 * Contacts whose forces are combinations of a few modes: there is one unilateral constraint per mode, instead of one per
 * contact.
 *
 * The modes are defined on the points of one of the two objects. They must be nonnegative, so that the contact forces
 * only push the objects apart. With friction, the friction cones of the contacts are respected if the coefficients of a
 * mode are the same for the normal and the tangential directions of a point.
 *
 * lambdaModesPath: matrix with one column per mode
 * lambdaModesCoeffsPath: for each point, the row of its coefficients in the matrix of the modes, or -1 if there is never
 * a force on this point. With friction, there are three entries per point: for the normal, and the two tangents.
 */
template<class DataTypes>
class MORUnilateralInteractionConstraint : public UnilateralLagrangianConstraint<DataTypes>
{
public:
    SOFA_CLASS(SOFA_TEMPLATE(MORUnilateralInteractionConstraint,DataTypes), SOFA_TEMPLATE(UnilateralLagrangianConstraint,DataTypes));

    typedef typename DataTypes::VecCoord VecCoord;
    typedef typename DataTypes::VecDeriv VecDeriv;
    typedef typename DataTypes::MatrixDeriv MatrixDeriv;
    typedef typename DataTypes::MatrixDeriv::RowConstIterator MatrixDerivRowConstIterator;
    typedef typename DataTypes::MatrixDeriv::ColConstIterator MatrixDerivColConstIterator;
    typedef typename DataTypes::MatrixDeriv::RowIterator MatrixDerivRowIterator;
    typedef typename DataTypes::MatrixDeriv::ColIterator MatrixDerivColIterator;
    typedef typename DataTypes::Coord Coord;
    typedef typename DataTypes::Deriv Deriv;
    typedef typename Coord::value_type Real;
    typedef typename core::behavior::MechanicalState<DataTypes> MechanicalState;

    typedef core::behavior::BaseLagrangianConstraint::ConstraintBlockInfo ConstraintBlockInfo;
    typedef core::behavior::BaseLagrangianConstraint::PersistentID PersistentID;

    typedef core::behavior::BaseLagrangianConstraint::VecConstraintBlockInfo VecConstraintBlockInfo;
    typedef core::behavior::BaseLagrangianConstraint::VecPersistentID VecPersistentID;


    typedef core::objectmodel::Data<VecCoord>		DataVecCoord;
    typedef core::objectmodel::Data<VecDeriv>		DataVecDeriv;
    typedef core::objectmodel::Data<MatrixDeriv>    DataMatrixDeriv;

    typedef typename core::behavior::PairInteractionConstraint<DataTypes> Inherit;
    typedef UnilateralLagrangianConstraint<DataTypes> Inherit1;

    std::string m_lambdaModesPath;
    std::string m_lambdaModesCoeffsPath;
    Eigen::MatrixXd lambdaModes;
    Eigen::MatrixXi contactIndices;
    /// Modes acting on the current contacts
    sofa::type::vector<unsigned int> reducedContacts;


protected:

    using UnilateralLagrangianConstraint<DataTypes>::contacts;
    using UnilateralLagrangianConstraint<DataTypes>::yetIntegrated;
    using UnilateralLagrangianConstraint<DataTypes>::customTolerance;

    using UnilateralLagrangianConstraint<DataTypes>::contactsStatus;

    /// True if the modes are defined on the points of the first object, false for the second one
    bool m_isFirstObjectReduced;
    unsigned int m_firstConstraintId { 0 };
    /// Coefficients of the modes (columns) on the current contacts: 1 row per contact, or 3 with friction
    Eigen::MatrixXd m_contactModes;

    unsigned int getNbLinesPerContact() const;

    /// Compute m_contactModes and reducedContacts from the current contacts
    void computeContactModes();

    template<class ComputeViolation>
    void projectViolation(linearalgebra::BaseVector* v, const ComputeViolation& computeViolation);

    void getPositionViolation(linearalgebra::BaseVector *v) override;
    void getVelocityViolation(linearalgebra::BaseVector *v) override;

public:

    using UnilateralLagrangianConstraint<DataTypes>::constraintId;
protected:
    MORUnilateralInteractionConstraint(MechanicalState* object1=nullptr, MechanicalState* object2=nullptr, std::string lambdaModesPath="",std::string lambdaModesCoeffsPath="", bool isFirstObjectReduced=false);
    ~MORUnilateralInteractionConstraint();

public:
    void buildConstraintMatrix(const core::ConstraintParams* cParams, DataMatrixDeriv &c1, DataMatrixDeriv &c2, unsigned int &cIndex
            , const DataVecCoord &x1, const DataVecCoord &x2) override;

    void getConstraintInfo(const core::ConstraintParams* cParams, VecConstraintBlockInfo& blocks, VecPersistentID& ids) override;

    void getConstraintResolution(const core::ConstraintParams *,std::vector<core::behavior::ConstraintResolution*>& resTab, unsigned int& offset) override;
};


#if  !defined(MOR_MORUNILATERALINTERACTIONCONSTRAINT_CPP)
extern template class SOFA_MODELORDERREDUCTION_API MORUnilateralInteractionConstraint<defaulttype::Vec3Types>;
#endif
} // namespace sofa::component::constraint::lagrangian::model

#endif // SOFA_COMPONENT_CONSTRAINTSET_UNILATERALINTERACTIONCONSTRAINT_H
