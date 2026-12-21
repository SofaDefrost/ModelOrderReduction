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
#ifndef MOR_MORUNILATERALINTERACTIONCONSTRAINT_INL
#define MOR_MORUNILATERALINTERACTIONCONSTRAINT_INL

#include "MORUnilateralInteractionConstraint.h"
#include <sofa/component/constraint/lagrangian/model/UnilateralLagrangianConstraint.inl>
#include <sofa/core/visual/VisualParams.h>
#include <cmath>
#include <sofa/type/Vec.h>
#include <sofa/type/RGBAColor.h>
#include <sofa/linearalgebra/BaseVector.h>
#include <sofa/linearalgebra/FullVector.h>
#include "../loader/MatrixLoader.h"
#include "../loader/MatrixLoader.inl"

namespace sofa::component::constraint::lagrangian::model
{
using sofa::component::loader::MatrixLoader;
template<class DataTypes>
MORUnilateralInteractionConstraint<DataTypes>::MORUnilateralInteractionConstraint(MechanicalState* object1, MechanicalState* object2, std::string lambdaModesPath, std::string lambdaModesCoeffsPath, bool isFirstObjectReduced)
    : UnilateralLagrangianConstraint<DataTypes>(object1,object2)
    , m_lambdaModesPath(lambdaModesPath)
    , m_lambdaModesCoeffsPath(lambdaModesCoeffsPath)
    , m_isFirstObjectReduced(isFirstObjectReduced)
{
    MatrixLoader<Eigen::MatrixXd> modesLoader;
    modesLoader.setFileName(m_lambdaModesPath);
    modesLoader.load();
    modesLoader.getMatrix(lambdaModes);

    MatrixLoader<Eigen::MatrixXi> indicesLoader;
    indicesLoader.setFileName(m_lambdaModesCoeffsPath);
    indicesLoader.load();
    indicesLoader.getMatrix(contactIndices);
}

template<class DataTypes>
MORUnilateralInteractionConstraint<DataTypes>::~MORUnilateralInteractionConstraint()
{}

template<class DataTypes>
unsigned int MORUnilateralInteractionConstraint<DataTypes>::getNbLinesPerContact() const
{
    return !contacts.empty() && contacts[0].parameters.hasTangentialComponent() ? 3 : 1;
}

template<class DataTypes>
void MORUnilateralInteractionConstraint<DataTypes>::computeContactModes()
{
    const auto nbLines = getNbLinesPerContact();
    const auto reducedPoint = [this](const auto& c) { return m_isFirstObjectReduced ? c.m1 : c.m2; };

    // The force of a point is shared between its contacts
    std::map<int, unsigned int> nbContactsOfPoint;
    for (const auto& c : contacts)
    {
        ++nbContactsOfPoint[reducedPoint(c)];
    }

    m_contactModes.setZero(nbLines * contacts.size(), lambdaModes.cols());
    for (std::size_t i = 0; i < contacts.size(); ++i)
    {
        const int point = reducedPoint(contacts[i]);
        for (unsigned int line = 0; line < nbLines; ++line)
        {
            const Eigen::Index entry = nbLines * point + line;
            const int row = entry < contactIndices.rows() ? contactIndices(entry, 0) : -1;
            if (row >= 0 && row < lambdaModes.rows())
            {
                m_contactModes.row(nbLines * i + line) = lambdaModes.row(row) / nbContactsOfPoint[point];
            }
        }
    }

    // A mode without any normal force on the current contacts is not a constraint. If the forces are negligible compared
    // to the ones of the complete mode, the constraint would be singular
    reducedContacts.clear();
    for (Eigen::Index mode = 0; mode < m_contactModes.cols(); ++mode)
    {
        const double threshold = 1e-8 * lambdaModes.col(mode).cwiseAbs().maxCoeff();
        for (std::size_t i = 0; i < contacts.size(); ++i)
        {
            if (std::abs(m_contactModes(nbLines * i, mode)) > threshold)
            {
                reducedContacts.push_back(static_cast<unsigned int>(mode));
                break;
            }
        }
    }
}

template<class DataTypes>
void MORUnilateralInteractionConstraint<DataTypes>::buildConstraintMatrix(const core::ConstraintParams* cParams, DataMatrixDeriv &c1_d, DataMatrixDeriv &c2_d, unsigned int &contactId
        , const DataVecCoord &x1, const DataVecCoord &x2)
{
    assert(this->mstate1);
    assert(this->mstate2);

    if (this->mstate1 == this->mstate2)
    {
        // The self-collisions are not reduced
        Inherit1::buildConstraintMatrix(cParams, c1_d, c2_d, contactId, x1, x2);
        return;
    }

    computeContactModes();
    m_firstConstraintId = contactId;

    helper::WriteAccessor<DataMatrixDeriv> c1 = c1_d;
    helper::WriteAccessor<DataMatrixDeriv> c2 = c2_d;
    const auto nbLines = getNbLinesPerContact();

    for (const auto mode : reducedContacts)
    {
        for (unsigned int line = 0; line < nbLines; ++line)
        {
            MatrixDerivRowIterator c1_it = c1->writeLine(contactId);
            MatrixDerivRowIterator c2_it = c2->writeLine(contactId);
            for (std::size_t i = 0; i < contacts.size(); ++i)
            {
                const Real coefficient = m_contactModes(nbLines * i + line, mode);
                if (coefficient != 0)
                {
                    const auto& c = contacts[i];
                    const Deriv& direction = line == 0 ? c.norm : (line == 1 ? c.t : c.s);
                    c1_it.addCol(c.m1, -direction * coefficient);
                    c2_it.addCol(c.m2, direction * coefficient);
                }
            }
            ++contactId;
        }
    }
}

template<class DataTypes>
template<class ComputeViolation>
void MORUnilateralInteractionConstraint<DataTypes>::projectViolation(linearalgebra::BaseVector* v, const ComputeViolation& computeViolation)
{
    // The violation of all the contacts is computed in a local vector...
    const auto nbLines = getNbLinesPerContact();
    for (std::size_t i = 0; i < contacts.size(); ++i)
    {
        contacts[i].id = static_cast<unsigned int>(nbLines * i);
    }
    linearalgebra::FullVector<SReal> violation(static_cast<sofa::SignedIndex>(nbLines * contacts.size()));
    computeViolation(&violation);

    // ... then projected on the modes
    for (std::size_t k = 0; k < reducedContacts.size(); ++k)
    {
        for (unsigned int line = 0; line < nbLines; ++line)
        {
            SReal projected = 0;
            for (std::size_t i = 0; i < contacts.size(); ++i)
            {
                const auto row = static_cast<sofa::SignedIndex>(nbLines * i + line);
                projected += m_contactModes(row, reducedContacts[k]) * violation[row];
            }
            v->set(static_cast<sofa::SignedIndex>(m_firstConstraintId + nbLines * k + line), projected);
        }
    }
}

template<class DataTypes>
void MORUnilateralInteractionConstraint<DataTypes>::getPositionViolation(linearalgebra::BaseVector *v)
{
    if (this->mstate1 == this->mstate2)
    {
        Inherit1::getPositionViolation(v);
        return;
    }
    projectViolation(v, [this](linearalgebra::BaseVector* violation) { Inherit1::getPositionViolation(violation); });
}

template<class DataTypes>
void MORUnilateralInteractionConstraint<DataTypes>::getVelocityViolation(linearalgebra::BaseVector *v)
{
    if (this->mstate1 == this->mstate2)
    {
        Inherit1::getVelocityViolation(v);
        return;
    }
    projectViolation(v, [this](linearalgebra::BaseVector* violation) { Inherit1::getVelocityViolation(violation); });
}

template<class DataTypes>
void MORUnilateralInteractionConstraint<DataTypes>::getConstraintInfo(const core::ConstraintParams* cParams, VecConstraintBlockInfo& blocks, VecPersistentID& ids)
{
    if (this->mstate1 == this->mstate2)
    {
        Inherit1::getConstraintInfo(cParams, blocks, ids);
        return;
    }
    if (reducedContacts.empty())
    {
        return;
    }

    ConstraintBlockInfo info;
    info.parent = this;
    info.const0 = m_firstConstraintId;
    info.nbLines = getNbLinesPerContact();
    info.hasId = true;
    info.offsetId = static_cast<int>(ids.size());
    info.nbGroups = static_cast<int>(reducedContacts.size());
    for (const auto mode : reducedContacts)
    {
        // Negative if the constraint is new, hence never null
        const auto id = static_cast<PersistentID>(mode) + 1;
        ids.push_back(yetIntegrated ? id : -id);
    }
    yetIntegrated = true;
    blocks.push_back(info);
}

template<class DataTypes>
void MORUnilateralInteractionConstraint<DataTypes>::getConstraintResolution(const core::ConstraintParams* cParams, std::vector<core::behavior::ConstraintResolution*>& resTab, unsigned int& offset)
{
    if (this->mstate1 == this->mstate2)
    {
        Inherit1::getConstraintResolution(cParams, resTab, offset);
        return;
    }

    delete[] contactsStatus;
    contactsStatus = nullptr;
    if (reducedContacts.empty())
    {
        return;
    }
    contactsStatus = new bool[reducedContacts.size()]();

    const auto& parameters = contacts[0].parameters;
    for (std::size_t k = 0; k < reducedContacts.size(); ++k)
    {
        if (parameters.hasTangentialComponent())
        {
            auto* resolution = new UnilateralConstraintResolutionWithFriction(parameters.mu, nullptr, &contactsStatus[k]);
            resolution->setTolerance(customTolerance);
            resTab[offset] = resolution;
            offset += 3;
        }
        else
        {
            resTab[offset++] = new UnilateralConstraintResolution();
        }
    }
}
} // namespace sofa::component::constraint::lagrangian::model

#endif
