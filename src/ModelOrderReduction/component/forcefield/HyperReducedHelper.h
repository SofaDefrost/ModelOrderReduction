/******************************************************************************
*            Model Order Reduction plugin for SOFA                            *
*                         version 1.0                                         *
*                       Copyright © Inria                                     *
*                       All rights reserved                                   *
*                       2018                                                  *
*                                                                             *
* This software is under the GNU General Public License v2 (GPLv2)            *
*            https://www.gnu.org/licenses/licenses.en.html                    *
*                                                                             *
*                                                                             *
*                                                                             *
* Authors: Olivier Goury, Felix Vanneste                                      *
*                                                                             *
* Contact information: https://project.inria.fr/modelorderreduction/contact   *
******************************************************************************/
#pragma once
#include <ModelOrderReduction/config.h>

#include <sofa/core/behavior/BaseMechanicalState.h>
#include <sofa/core/objectmodel/Event.h>
#include <sofa/simulation/AnimateBeginEvent.h>
#include <sofa/simulation/AnimateEndEvent.h>
#include <sofa/defaulttype/DataTypeInfo.h>
#include <sofa/simulation/Visitor.h>

#include <sofa/core/objectmodel/Data.h>
#include <sofa/core/objectmodel/BaseObject.h>
#include <sofa/core/behavior/ForceField.h>
#include <fstream> // for reading the file
#include <iostream>
#include <Eigen/Sparse>

#include <ModelOrderReduction/component/loader/MatrixLoader.h>
#include <sofa/core/objectmodel/BaseContext.h>
#include <sofa/type/vector.h>


namespace modelorderreduction
{

using namespace sofa;
using sofa::component::loader::MatrixLoader;

class SOFA_MODELORDERREDUCTION_API HyperReducedHelper : public virtual sofa::core::objectmodel::BaseObject
{
public:

    SOFA_CLASS(HyperReducedHelper, sofa::core::objectmodel::BaseObject);

    // Reduced order model SOFA Data parameters
    Data< bool > d_prepareECSW;
    Data<unsigned int> d_nbModes;
    Data<std::string> d_modesPath;
    Data<unsigned int> d_nbTrainingSet;
    Data<unsigned int> d_periodSaveGIE;

    Data< bool > d_performECSW;
    Data<std::string> d_RIDPath;
    Data<std::string> d_weightsPath;

    /// Selection of elements given directly, instead of the files RIDPath and weightsPath
    Data<sofa::type::vector<sofa::Index>> d_elementIndices;
    Data<sofa::type::vector<double>> d_elementWeights;

    /// Output of the force of each element on each of its nodes, for the training of the hyper-reduction
    Data<bool> d_recordElementForces;
    Data<sofa::type::vector<double>> d_elementForces;
    Data<sofa::type::vector<sofa::Index>> d_elementNodes;

    // Reduced order model variables
    Eigen::MatrixXd m_modes;
    //sofa::type::vector<sofa::type::vector<double>> Gie;
    std::vector<std::vector<double> > Gie;
    Eigen::VectorXd weights;
    Eigen::VectorXi reducedIntegrationDomain;
    unsigned int m_RIDsize;

    /// Values of d_elementForces and d_elementNodes, while addForce is computing them
    sofa::type::vector<double> m_elementForces;
    sofa::type::vector<sofa::Index> m_elementNodes;
    unsigned int m_nbElements { 0 };

    HyperReducedHelper();

    void initMOR(unsigned int nbElements, bool printLog = false);

    template<class DataTypes>
    void updateGie(const std::vector<unsigned int> indexList, const std::vector<typename DataTypes::Deriv> contrib, const unsigned int numElem);


    void saveGieFile(unsigned int nbElements);

private:
    void initSelection(unsigned int nbElements);
};


template <class DataTypes>
void HyperReducedHelper::updateGie(const std::vector<unsigned> indexList,
    const std::vector<typename DataTypes::Deriv> contrib, const unsigned numElem)
{
    if (d_recordElementForces.getValue())
    {
        const std::size_t nbNodes = indexList.size();
        if (m_elementNodes.size() != m_nbElements * nbNodes)
        {
            m_elementNodes.assign(m_nbElements * nbNodes, 0);
            m_elementForces.assign(m_elementNodes.size() * DataTypes::deriv_total_size, 0.);
        }
        if (numElem < m_nbElements)
        {
            for (std::size_t i = 0; i < nbNodes; ++i)
            {
                m_elementNodes[numElem * nbNodes + i] = indexList[i];
                for (std::size_t j = 0; j < DataTypes::deriv_total_size; ++j)
                {
                    m_elementForces[(numElem * nbNodes + i) * DataTypes::deriv_total_size + j] = contrib[i][j];
                }
            }
        }
    }

    if (d_prepareECSW.getValue())
    {
        size_t nbNodesPerElement = indexList.size();
        std::vector<double> GieUnit(d_nbModes.getValue());
        int numTest = int(this->getContext()->getTime()/this->getContext()->getDt());
        if (numTest%d_periodSaveGIE.getValue() == 0)       // Take a measure every periodSaveGIE timesteps
        {
            numTest = numTest/d_periodSaveGIE.getValue();
            for (unsigned int modNum = 0 ; modNum < d_nbModes.getValue() ; modNum++)
            {
                GieUnit[modNum] = 0;
                for (unsigned int i=0; i<nbNodesPerElement; i++){
                    GieUnit[modNum] += contrib[i]*typename DataTypes::Deriv(m_modes(3*indexList[i],modNum),m_modes(3*indexList[i]+1,modNum),m_modes(3*indexList[i]+2,modNum));
                }
            }
            for (unsigned int i = 0 ; i < d_nbModes.getValue() ; i++)
            {
                if ( d_nbModes.getValue()*numTest < d_nbModes.getValue()*d_nbTrainingSet.getValue() )
                {
                    Gie[d_nbModes.getValue()*numTest+i][numElem] = GieUnit[i];
                }
            }
        }
    }

}
} // namespace modelorderreduction

