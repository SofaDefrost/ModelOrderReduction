# ModelOrderReduction plugin for SOFA

<br>

[![Documentation](https://img.shields.io/badge/doc-README-green.svg)](python/mor/README.md)
[![Discord](https://img.shields.io/badge/chat-on_Discord-darkred.svg)](https://discord.com/channels/1196920567614419024/1196922978731049020)
[![Support](https://img.shields.io/badge/support-on_GitHub_Discussions-blue.svg)](https://github.com/sofa-framework/sofa/discussions/categories/modelorderreduction)

![download](https://img.shields.io/github/downloads/SofaDefrost/ModelOrderReduction/total.svg)
![forks](https://img.shields.io/github/forks/SofaDefrost/ModelOrderReduction.svg)
![stars](https://img.shields.io/github/stars/SofaDefrost/ModelOrderReduction.svg)

#

<br>

[![CI](https://github.com/SofaDefrost/ModelOrderReduction/actions/workflows/ci.yml/badge.svg)](https://github.com/SofaDefrost/ModelOrderReduction/actions/workflows/ci.yml)   


**Latest binaries on** :arrow_double_down:

[![ubuntu](https://img.shields.io/badge/Ubuntu-E95420?style=for-the-badge&logo=ubuntu&logoColor=white)](https://github.com/SofaDefrost/ModelOrderReduction/releases/download/release-master/ModelOrderReduction_master_for-SOFA-master_Linux.zip)
[![Windows](https://img.shields.io/badge/Windows-0078D6?style=for-the-badge&logo=windows&logoColor=white)](https://github.com/SofaDefrost/ModelOrderReduction/releases/download/release-master/ModelOrderReduction_master_for-SOFA-master_Windows.zip)
[![Mac](https://img.shields.io/badge/mac%20os-000000?style=for-the-badge&logo=apple&logoColor=white)](https://github.com/SofaDefrost/ModelOrderReduction/releases/download/release-master/ModelOrderReduction_master_for-SOFA-master_macOS.zip)

<br>

This plugin speeds up the simulation of deformable objects in SOFA by reducing their number of degrees of freedom, and
the number of elements and contacts to compute. The original scene is not rewritten: a reduced model is computed once,
then applied to the scene.

## Quick start

Compute the reduced model, once, in a Python script:

```python
import mor
import my_scene
from mor.excitations import Ramp

pull = Ramp("cable_node/cable", increment=1, maximum=5)

if __name__ == "__main__":
    mor.train(my_scene.createScene, "beam", "path/to/the/model", excitation=pull, nb_steps=pull.nb_steps)
```

Use it in a scene:

```python
import mor
import my_scene

def createScene(root):
    my_scene.createScene(root)
    mor.apply(root.beam, "path/to/the/model")
```

The reduced model only reproduces the kind of motions seen in the training: the excitation must cover the motions
expected in the simulation.

**[Full documentation of `mor`](python/mor/README.md)**

## Features

- **Reduced space**: deformation modes computed by POD, with optional translation modes for objects which are not attached
- **Hyper-reduction**: selection of a few weighted elements, or constant reduced stiffness for linear elasticity
- **Contact reduction** (optional): one constraint per contact mode instead of one per contact
- Several reduced objects in the same scene, and training simulations in parallel
- Extensible: a new method is one Python file

## Requirements

- SOFA, with [SofaPython3](https://github.com/sofa-framework/SofaPython3)
- NumPy
- [SoftRobots](https://github.com/SofaDefrost/SoftRobots), only for some examples

To build the plugin, see [how to build a plugin](https://www.sofa-framework.org/community/doc/plugins/build-a-plugin-from-sources/).

## Examples

Each example contains the original scene (`X.py`), the training (`X_train.py`), the reduced scene (`X_reduced.py`) and
the reduced model (`X_model`), so the reduced scene can be run directly:

```
runSofa -l SofaPython3 examples/hexaBeam/HexaBeam_reduced.py
```

| Example | Shows |
|---|---|
| [hexaBeam](examples/hexaBeam) | A good first example: a beam actuated by two cables |
| [cantileverBeam](examples/cantileverBeam) | Linear elasticity with a constant reduced stiffness |
| [liver](examples/organs/liver) | Organ, including a hyperelastic version |
| [SphereOnAPlane](examples/SphereOnAPlane) | Contact reduction, with friction |
| [crossedBeams](examples/crossedBeams) | Two reduced objects in contact |
| [diamond](examples/softRobots/diamond) | Soft robot, trained in parallel |
| [pinchingFingers](examples/softRobots/pinchingFingers) | Two reduced fingers gripping an unreduced ball |
| [sofiaComplete](examples/softRobots/sofiaLeg/sofiaComplete) | A complete walking robot |

## Migration from the previous API

`mor.reduction`, `mor.animation`, `mor.wrapper`, `mor.utility` and `mor.gui`, which generated scene files, are
deprecated and will be removed. See the
[migration guide](python/mor/README.md#migration-from-the-previous-api). Models which are already computed can be
converted with `mor.load_legacy_model`.

## Support

- Questions: [GitHub Discussions](https://github.com/sofa-framework/sofa/discussions/categories/modelorderreduction) or
  [Discord](https://discord.com/channels/1196920567614419024/1196922978731049020)
- Bugs: [issues](https://github.com/SofaDefrost/ModelOrderReduction/issues)

## How to cite

Olivier Goury and Christian Duriez, *Fast, Generic, and Reliable Control and Simulation of Soft Robots Using Model Order
Reduction*, IEEE Transactions on Robotics, 34(6), 1565-1576, 2018. [doi:10.1109/tro.2018.2861900](https://doi.org/10.1109/tro.2018.2861900)

```bibtex
@article{Goury2018,
  author = {Olivier Goury and Christian Duriez},
  title = {Fast, Generic, and Reliable Control and Simulation of Soft Robots Using Model Order Reduction},
  journal = {{IEEE} Transactions on Robotics},
  volume = {34},
  number = {6},
  pages = {1565--1576},
  year = {2018},
  month = dec,
  doi = {10.1109/tro.2018.2861900}
}
```

## AUTHOR :

 - [Team DEFROST (INRIA/CRISTAL), Lille](https://www.defrost.inria.fr/)


## LICENCE :

 - [GPL 2](LICENSE)
