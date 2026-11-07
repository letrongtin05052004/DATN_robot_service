cmake_minimum_required(VERSION 3.8)
project(adam_bringup)

find_package(ament_cmake REQUIRED)

install(
  DIRECTORY launch config urdf worlds meshes maps
  DESTINATION share/${PROJECT_NAME}
)

install(PROGRAMS ../../scripts/iuh_dynamic_obstacle.py ../../scripts/start_navigation_when_ready.py
  DESTINATION lib/${PROJECT_NAME}
)

if(BUILD_TESTING)
  enable_testing()
  find_package(Python3 REQUIRED COMPONENTS Interpreter)
  add_test(
    NAME check_scaffold
    COMMAND ${Python3_EXECUTABLE} "${CMAKE_CURRENT_SOURCE_DIR}/../../tests/check_scaffold.py"
  )
  add_test(
    NAME check_iuh_scene
    COMMAND ${Python3_EXECUTABLE} "${CMAKE_CURRENT_SOURCE_DIR}/../../tests/check_iuh_scene.py"
  )
  add_test(
    NAME check_room_waypoints
    COMMAND ${Python3_EXECUTABLE} "${CMAKE_CURRENT_SOURCE_DIR}/../../tests/check_room_waypoints.py"
  )
endif()

ament_package()
