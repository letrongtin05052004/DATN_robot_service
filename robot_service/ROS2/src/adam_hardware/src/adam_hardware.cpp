#include "adam_hardware/adam_hardware.hpp"

#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>

#include <chrono>
#include <cmath>
#include <cstring>
#include <limits>
#include <sstream>

#include "hardware_interface/types/hardware_interface_type_values.hpp"
#include "rclcpp/rclcpp.hpp"

namespace adam_hardware
{

hardware_interface::CallbackReturn AdamSystemHardware::on_init(
  const hardware_interface::HardwareComponentInterfaceParams & params)
{
  if (hardware_interface::SystemInterface::on_init(params) != hardware_interface::CallbackReturn::SUCCESS)
  {
    return hardware_interface::CallbackReturn::ERROR;
  }

  // Parse parameters from URDF or set defaults
  spine_host_ = info_.hardware_parameters.count("spine_host") ?
    info_.hardware_parameters.at("spine_host") : "127.0.0.1";
  spine_port_ = info_.hardware_parameters.count("spine_port") ?
    std::stoi(info_.hardware_parameters.at("spine_port")) : 9090;

  sock_fd_ = -1;
  connected_ = false;

  hw_commands_l_ = 0.0;
  hw_commands_r_ = 0.0;
  hw_positions_l_ = 0.0;
  hw_positions_r_ = 0.0;
  hw_velocities_l_ = 0.0;
  hw_velocities_r_ = 0.0;

  // Joint names
  if (info_.joints.size() >= 2)
  {
    left_wheel_name_ = info_.joints[0].name;
    right_wheel_name_ = info_.joints[1].name;
  }
  else
  {
    left_wheel_name_ = "left_wheel_joint";
    right_wheel_name_ = "right_wheel_joint";
  }

  return hardware_interface::CallbackReturn::SUCCESS;
}

std::vector<hardware_interface::StateInterface> AdamSystemHardware::export_state_interfaces()
{
  std::vector<hardware_interface::StateInterface> state_interfaces;
  // Left wheel
  state_interfaces.emplace_back(hardware_interface::StateInterface(
    left_wheel_name_, hardware_interface::HW_IF_POSITION, &hw_positions_l_));
  state_interfaces.emplace_back(hardware_interface::StateInterface(
    left_wheel_name_, hardware_interface::HW_IF_VELOCITY, &hw_velocities_l_));

  // Right wheel
  state_interfaces.emplace_back(hardware_interface::StateInterface(
    right_wheel_name_, hardware_interface::HW_IF_POSITION, &hw_positions_r_));
  state_interfaces.emplace_back(hardware_interface::StateInterface(
    right_wheel_name_, hardware_interface::HW_IF_VELOCITY, &hw_velocities_r_));

  return state_interfaces;
}

std::vector<hardware_interface::CommandInterface> AdamSystemHardware::export_command_interfaces()
{
  std::vector<hardware_interface::CommandInterface> command_interfaces;
  command_interfaces.emplace_back(hardware_interface::CommandInterface(
    left_wheel_name_, hardware_interface::HW_IF_VELOCITY, &hw_commands_l_));
  command_interfaces.emplace_back(hardware_interface::CommandInterface(
    right_wheel_name_, hardware_interface::HW_IF_VELOCITY, &hw_commands_r_));

  return command_interfaces;
}

void AdamSystemHardware::connect_to_spine()
{
  if (connected_) return;

  sock_fd_ = socket(AF_INET, SOCK_STREAM, 0);
  if (sock_fd_ < 0) return;

  struct sockaddr_in serv_addr;
  std::memset(&serv_addr, 0, sizeof(serv_addr));
  serv_addr.sin_family = AF_INET;
  serv_addr.sin_port = htons(spine_port_);
  inet_pton(AF_INET, spine_host_.c_str(), &serv_addr.sin_addr);

  if (connect(sock_fd_, (struct sockaddr *)&serv_addr, sizeof(serv_addr)) == 0)
  {
    // Set socket to non-blocking
    int flags = fcntl(sock_fd_, F_GETFL, 0);
    fcntl(sock_fd_, F_SETFL, flags | O_NONBLOCK);
    connected_ = true;
    RCLCPP_INFO(rclcpp::get_logger("AdamSystemHardware"),
      "Connected to adam_spine at %s:%d", spine_host_.c_str(), spine_port_);
  }
  else
  {
    close(sock_fd_);
    sock_fd_ = -1;
  }
}

void AdamSystemHardware::disconnect_from_spine()
{
  if (connected_ && sock_fd_ >= 0)
  {
    // Send zero velocity before disconnect
    const char *stop_cmd = "CMD,0.000,0.000\n";
    ::write(sock_fd_, stop_cmd, std::strlen(stop_cmd));
    close(sock_fd_);
  }
  sock_fd_ = -1;
  connected_ = false;
}

hardware_interface::CallbackReturn AdamSystemHardware::on_activate(
  const rclcpp_lifecycle::State & /*previous_state*/)
{
  connect_to_spine();
  hw_commands_l_ = 0.0;
  hw_commands_r_ = 0.0;
  return hardware_interface::CallbackReturn::SUCCESS;
}

hardware_interface::CallbackReturn AdamSystemHardware::on_deactivate(
  const rclcpp_lifecycle::State & /*previous_state*/)
{
  disconnect_from_spine();
  return hardware_interface::CallbackReturn::SUCCESS;
}

hardware_interface::return_type AdamSystemHardware::read(
  const rclcpp::Time & /*time*/, const rclcpp::Duration & period)
{
  if (!connected_)
  {
    connect_to_spine();
    if (!connected_)
    {
      // Integrate command velocity as simple fallback simulation
      hw_positions_l_ += hw_commands_l_ * period.seconds();
      hw_positions_r_ += hw_commands_r_ * period.seconds();
      hw_velocities_l_ = hw_commands_l_;
      hw_velocities_r_ = hw_commands_r_;
      return hardware_interface::return_type::OK;
    }
  }

  char buf[512];
  ssize_t bytes_read = ::read(sock_fd_, buf, sizeof(buf) - 1);
  if (bytes_read > 0)
  {
    buf[bytes_read] = '\0';
    std::string data(buf);
    size_t pos = data.rfind("STATE,");
    if (pos != std::string::npos)
    {
      std::string line = data.substr(pos);
      size_t end_pos = line.find('\n');
      if (end_pos != std::string::npos)
      {
        line = line.substr(0, end_pos);
      }
      std::stringstream ss(line);
      std::string token;
      std::vector<std::string> parts;
      while (std::getline(ss, token, ','))
      {
        parts.push_back(token);
      }
      if (parts.size() >= 5)
      {
        try
        {
          hw_positions_l_ = std::stod(parts[1]);
          hw_positions_r_ = std::stod(parts[2]);
          hw_velocities_l_ = std::stod(parts[3]);
          hw_velocities_r_ = std::stod(parts[4]);
        }
        catch (const std::exception &)
        {
          // Ignore parse errors
        }
      }
    }
  }
  else if (bytes_read == 0)
  {
    // Server closed connection
    disconnect_from_spine();
  }

  return hardware_interface::return_type::OK;
}

hardware_interface::return_type AdamSystemHardware::write(
  const rclcpp::Time & /*time*/, const rclcpp::Duration & /*period*/)
{
  if (!connected_)
  {
    return hardware_interface::return_type::OK;
  }

  char cmd_buf[64];
  int len = snprintf(cmd_buf, sizeof(cmd_buf), "CMD,%.3f,%.3f\n", hw_commands_l_, hw_commands_r_);
  if (len > 0)
  {
    ssize_t sent = ::write(sock_fd_, cmd_buf, len);
    if (sent < 0 && (errno != EAGAIN && errno != EWOULDBLOCK))
    {
      disconnect_from_spine();
    }
  }

  return hardware_interface::return_type::OK;
}

}  // namespace adam_hardware

#include "pluginlib/class_list_macros.hpp"
PLUGINLIB_EXPORT_CLASS(adam_hardware::AdamSystemHardware, hardware_interface::SystemInterface)
