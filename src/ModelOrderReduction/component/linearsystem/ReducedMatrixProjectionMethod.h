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

#include <sofa/component/linearsystem/MatrixProjectionMethod.h>
#include <sofa/linearalgebra/CompressedRowSparseMatrix.h>
#include <Eigen/Dense>

namespace sofa::component::linearsystem
{

/**
 * Projection of a matrix into a reduced space: J^T K J, where the Jacobian J is the matrix of the modes.
 *
 * J is dense: each degree of freedom depends on all the reduced coordinates. The generic projection treats it as a
 * sparse matrix, and its cost is dominated by the sparse products. Here, J is stored as a dense matrix containing only
 * its non-empty rows, which are the degrees of freedom affected by the projected matrix (with a hyper-reduction, the
 * nodes of the selected elements). The product is computed with dense matrix operations.
 *
 * With areJacobiansConstant, the dense copy of J is computed only once.
 */
template<class TMatrix>
class ReducedMatrixProjectionMethod : public MatrixProjectionMethod<TMatrix>
{
public:
    SOFA_CLASS(SOFA_TEMPLATE(ReducedMatrixProjectionMethod, TMatrix), SOFA_TEMPLATE(MatrixProjectionMethod, TMatrix));
    using Block = typename TMatrix::Block;
    static_assert(std::is_arithmetic_v<Block>, "The projection is implemented only for scalar blocks");

protected:
    ReducedMatrixProjectionMethod() = default;

    void reinit() override;

    void computeProjection(
        const Eigen::Map<Eigen::SparseMatrix<Block, Eigen::RowMajor> > KMap,
        const sofa::type::fixed_array<std::shared_ptr<TMatrix>, 2> J,
        Eigen::SparseMatrix<Block, Eigen::RowMajor>& JT_K_J) override;

    /// Dense copy of the non-empty rows of J
    void compactJacobian(const TMatrix& J);

    using DenseMatrix = Eigen::Matrix<Block, Eigen::Dynamic, Eigen::Dynamic, Eigen::RowMajor>;

    /// The Jacobian from which m_denseJacobian has been computed
    const TMatrix* m_compactedJacobian { nullptr };
    /// The non-empty rows of J
    DenseMatrix m_denseJacobian;
    /// For each row of J: its row in m_denseJacobian, or -1 if it is empty
    sofa::type::vector<sofa::SignedIndex> m_compactRow;
    /// For each row of m_denseJacobian: its row in J
    sofa::type::vector<sofa::Index> m_jacobianRow;
    /// K J, for the non-empty rows of J
    DenseMatrix m_KJ;
};

#if !defined(SOFA_MODELORDERREDUCTION_REDUCEDMATRIXPROJECTIONMETHOD_CPP)
extern template class SOFA_MODELORDERREDUCTION_API ReducedMatrixProjectionMethod<linearalgebra::CompressedRowSparseMatrix<SReal> >;
#endif

}
