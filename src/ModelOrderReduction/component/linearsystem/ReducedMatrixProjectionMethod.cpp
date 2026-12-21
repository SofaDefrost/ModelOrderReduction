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
#define SOFA_MODELORDERREDUCTION_REDUCEDMATRIXPROJECTIONMETHOD_CPP
#include <ModelOrderReduction/component/linearsystem/ReducedMatrixProjectionMethod.h>
#include <sofa/component/linearsystem/MatrixProjectionMethod.inl>
#include <sofa/core/ObjectFactory.h>

namespace sofa::component::linearsystem
{

template <class TMatrix>
void ReducedMatrixProjectionMethod<TMatrix>::reinit()
{
    MatrixProjectionMethod<TMatrix>::reinit();
    m_compactedJacobian = nullptr;
}

template <class TMatrix>
void ReducedMatrixProjectionMethod<TMatrix>::compactJacobian(const TMatrix& J)
{
    const auto JMap = this->makeEigenMap(J);
    const auto nbRows = static_cast<sofa::Index>(JMap.rows());

    m_compactRow.assign(nbRows, -1);
    m_jacobianRow.clear();
    for (sofa::Index row = 0; row < nbRows; ++row)
    {
        if (JMap.outerIndexPtr()[row + 1] > JMap.outerIndexPtr()[row])
        {
            m_compactRow[row] = static_cast<sofa::SignedIndex>(m_jacobianRow.size());
            m_jacobianRow.push_back(row);
        }
    }

    m_denseJacobian.setZero(static_cast<Eigen::Index>(m_jacobianRow.size()), JMap.cols());
    for (std::size_t compact = 0; compact < m_jacobianRow.size(); ++compact)
    {
        for (typename decltype(JMap)::InnerIterator it(JMap, m_jacobianRow[compact]); it; ++it)
        {
            m_denseJacobian(static_cast<Eigen::Index>(compact), it.col()) = it.value();
        }
    }
    m_compactedJacobian = &J;
}

template <class TMatrix>
void ReducedMatrixProjectionMethod<TMatrix>::computeProjection(
    const Eigen::Map<Eigen::SparseMatrix<Block, Eigen::RowMajor> > KMap,
    const sofa::type::fixed_array<std::shared_ptr<TMatrix>, 2> J,
    Eigen::SparseMatrix<Block, Eigen::RowMajor>& JT_K_J)
{
    // Only the symmetric case J^T K J: a coupling between two different states uses the generic projection
    if (!J[0] || J[0] != J[1])
    {
        MatrixProjectionMethod<TMatrix>::computeProjection(KMap, J, JT_K_J);
        return;
    }

    // When the Jacobians are not constant, a new Jacobian may be allocated at the address of the previous one
    if (m_compactedJacobian != J[0].get() || !this->d_areJacobiansConstant.getValue())
    {
        compactJacobian(*J[0]);
    }

    // K J, only for the rows multiplied by a non-empty row of J^T
    const auto nbCompactRows = static_cast<Eigen::Index>(m_jacobianRow.size());
    m_KJ.setZero(nbCompactRows, m_denseJacobian.cols());
    for (Eigen::Index compact = 0; compact < nbCompactRows; ++compact)
    {
        auto KJRow = m_KJ.row(compact);
        for (typename Eigen::Map<Eigen::SparseMatrix<Block, Eigen::RowMajor> >::InnerIterator it(KMap, m_jacobianRow[compact]); it; ++it)
        {
            const auto column = m_compactRow[it.col()];
            if (column >= 0)
            {
                KJRow.noalias() += it.value() * m_denseJacobian.row(column);
            }
        }
    }

    const DenseMatrix product = m_denseJacobian.transpose() * m_KJ;
    JT_K_J = product.sparseView();
}

void registerReducedMatrixProjectionMethod(sofa::core::ObjectFactory* factory)
{
    factory->registerObjects(sofa::core::ObjectRegistrationData(
        "Projection of a matrix into a reduced space, where the Jacobian of the mapping is dense")
        .add< ReducedMatrixProjectionMethod<linearalgebra::CompressedRowSparseMatrix<SReal> > >(true));
}

template class SOFA_MODELORDERREDUCTION_API ReducedMatrixProjectionMethod<linearalgebra::CompressedRowSparseMatrix<SReal> >;

}
