pybind11_add_module(_acquisition MODULE system.cpp)
install(TARGETS _acquisition LIBRARY DESTINATION FlowCyPy RUNTIME DESTINATION FlowCyPy)
