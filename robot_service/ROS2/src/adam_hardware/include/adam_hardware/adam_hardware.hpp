#ifndef ADAM_HARDWARE__ADAM_HARDWARE_HPP_
#define ADAM_HARDWARE__ADAM_HARDWARE_HPP_

#include <memory>
#include <string>
#include <vector>

#include "hardware_interface/handle.hpp"
#include "hardware_interface/hardware_info.hpp"
#include "hardware_interface/system_interface.hpp"
#include "hardware_interface/types/hardware_interface_return_values.hpp"
#include "rclcpp/macros.hpp"
#include "rclcpp_lifecycle/node_interfaces/lifecycle_node_interface.hpp"
#include "rclcpp_lifecycle/state.hpp"

namespace adam_hardware
{

class AdamSystemHardware : public hardware_interface::SystemInterface
{
public:
  RCLCPP_SMART_PTR_DEFINITIONS(AdamSystemHardware)

  hardware_interface::CallbackReturn on_init(
    const hardware_interface::HardwareComponentInterfaceParams & params) override;

  std::vector<hardware_interface::StateInterface> export_state_interfaces() override;

  std::vector<hardware_interface::CommandInterface> export_command_interfaces() override;

  hardware_interface::CallbackReturn on_activate(
    const rclcpp_lifecycle::State & previous_state) override;

  hardware_interface::CallbackReturn on_deactivate(
    const rclcpp_lifecycle::State & previous_state) override;

  hardware_interface::return_type read(
    const rclcpp::Time & time, const rclcpp::Duration & period) override;

  hardware_interface::return_type write(
    const rclcpp::Time & time, const rclcpp::Duration & period) override;

private:
  void connect_to_spine();
  void disconnect_from_spine();

  std::string spine_host_;
  int spine_port_;
  int sock_fd_;
  bool connected_;

  // Command & State buffers
  double hw_commands_l_;
  double hw_commands_r_;
  double hw_positions_l_;
  double hw_positions_r_;
  double hw_velocities_l_;
  double hw_velocities_r_;

  std::string left_wheel_name_;
  std::string right_wheel_name_;
};

}  // namespace adam_hardware

#endif  // ADAM_HARDWARE__ADAM_HARDWARE_HPP_
