cmake_minimum_required(VERSION 3.12)

project(ModelOrderReduction_test)

sofa_find_package(Sofa.Testing REQUIRED)
sofa_find_package(Sofa.Simulation.Graph REQUIRED)

find_package(Threads REQUIRED)

set(SOURCE_FILES
    ModelOrderReduction_test.cpp
)

add_executable(${PROJECT_NAME} ${SOURCE_FILES})

target_link_libraries(${PROJECT_NAME} ModelOrderReduction Sofa.Testing Sofa.Simulation.Graph)

# Tests of the Python package mor. They use its sources, not the copy made in the build directory at the configuration
find_package(SofaPython3 QUIET)
find_package(Python 3 QUIET COMPONENTS Interpreter)

# SofaPython3_DIR is lib/cmake in the build directory of SOFA, and lib/cmake/SofaPython3 once installed
set(SOFA_SITE_PACKAGES "")
foreach(lib_directory "${SofaPython3_DIR}/.." "${SofaPython3_DIR}/../..")
    if(EXISTS "${lib_directory}/python3/site-packages/Sofa/__init__.py")
        get_filename_component(SOFA_SITE_PACKAGES "${lib_directory}/python3/site-packages" ABSOLUTE)
    endif()
endforeach()

if(SOFA_SITE_PACKAGES AND Python_Interpreter_FOUND)
    set(PYTHON_TEST ModelOrderReduction_python_test)
    add_test(NAME ${PYTHON_TEST}
        COMMAND ${Python_EXECUTABLE} -m unittest discover -v -s ${CMAKE_CURRENT_SOURCE_DIR}/python)
    set_tests_properties(${PYTHON_TEST} PROPERTIES
        TIMEOUT 900
        # The last one is the first in the path
        ENVIRONMENT_MODIFICATION "PYTHONPATH=path_list_prepend:${SOFA_SITE_PACKAGES};PYTHONPATH=path_list_prepend:${ModelOrderReduction_SOURCE_DIR}/python;SOFA_PLUGIN_PATH=path_list_prepend:$<TARGET_FILE_DIR:ModelOrderReduction>")
    if(CMAKE_PROJECT_NAME STREQUAL "Sofa")
        # Otherwise, SOFA_ROOT is given by the user, or guessed by SofaPython3
        set_tests_properties(${PYTHON_TEST} PROPERTIES
            ENVIRONMENT "SOFA_ROOT=${CMAKE_BINARY_DIR};SOFA_BUILD_CONFIGURATION=$<CONFIG>")
    endif()
else()
    message(WARNING "${PROJECT_NAME}: SofaPython3 or the Python interpreter has not been found. The Python tests are not added to CTest")
endif()
