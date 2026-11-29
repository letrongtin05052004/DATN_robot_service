cmake_minimum_required(VERSION 3.8)
project(adam_bringup)

find_package(ament_cmake REQUIRED)

install(
  DIRECTORY launch config urdf worlds meshes maps models
  DESTINATION share/${PROJECT_NAME}
)

install(PROGRAMS ../../scripts/home_landmark.py ../../scripts/iuh_dynamic_obstacle.py ../../scripts/start_navigation_when_ready.py ../../scripts/manual_room_test.py ../../scripts/dynamic_speed_guard.py ../../scripts/adam_nav_bridge.py ../../scripts/contract_checker.py ../../scripts/benchmark_compare.py ../../scripts/adam_spine_bridge.py ../../scripts/manhattan_yaw_corrector.py
  DESTINATION lib/${PROJECT_NAME}
)
install(FILES ../../scripts/crowd_dashboard.py ../../scripts/crowd_scenarios.py ../../scripts/dynamic_dashboard.py ../../scripts/dynamic_scenarios.py ../../scripts/pedestrian_model.py ../../scripts/random_static_obstacles.py ../../scripts/adam_manual_core.py ../../scripts/adam_nav_bridge_core.py DESTINATION lib/${PROJECT_NAME})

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
  add_test(NAME check_pedestrian_dashboard COMMAND ${Python3_EXECUTABLE} "${CMAKE_CURRENT_SOURCE_DIR}/../../tests/check_pedestrian_dashboard.py")
  add_test(
    NAME check_manual_room_test
    COMMAND ${Python3_EXECUTABLE} "${CMAKE_CURRENT_SOURCE_DIR}/../../tests/check_manual_room_test.py"
  )
  add_test(
    NAME test_adam_nav_bridge_core
    COMMAND ${Python3_EXECUTABLE} "${CMAKE_CURRENT_SOURCE_DIR}/../../tests/test_adam_nav_bridge_core.py"
  )
  add_test(
    NAME test_contract_and_benchmark
    COMMAND ${Python3_EXECUTABLE} "${CMAKE_CURRENT_SOURCE_DIR}/../../tests/test_contract_and_benchmark.py"
  )
  add_test(
    NAME test_adam_spine_bridge
    COMMAND ${Python3_EXECUTABLE} -m pytest "${CMAKE_CURRENT_SOURCE_DIR}/../../scripts/test_adam_spine_bridge.py" -v
  )
endif()

ament_package()
