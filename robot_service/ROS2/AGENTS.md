# Quy định Điều phối Subagent - ROS2

- **Phạm vi quyền sở hữu:** Chỉ thao tác trong `ROS2/**`. Tuyệt đối không chỉnh sửa mã nguồn ứng dụng ngoài, `.ai-flow/**` cũ hoặc file gốc workspace.
- **Mục tiêu kiểm tra trực quan (Inspect-Only):** Giai đoạn hiện tại chỉ phục vụ quan sát RViz2 và kiểm tra cấu trúc. Tuyệt đối không tạo driver động cơ giả lập, không tạo file launch tự hành rỗng khi chưa có thông số phần cứng thực tế.
- **An toàn chuyển động:** Không cho phép LLM gửi lệnh trực tiếp vào `cmd_vel`. Mọi điều khiển phải tuân thủ chuỗi: Planner -> Controller -> Velocity Smoother -> Collision Monitor -> Driver -> MCU Watchdog. Dừng khẩn phần cứng độc lập; watchdog có timeout đã đo, không bảo đảm dừng tức thì.
- **Độc quyền TF:** Một cặp frame chỉ do đúng một node phát sóng. Tuyệt đối không chạy đồng thời AMCL và SLAM Toolbox.
- **Môi trường thực thi:** ROS 2 Jazzy chạy trên Python 3.12 hệ thống của Ubuntu 24.04 (PEP 668). Mã nguồn AI/LLM và giọng nói phải nằm trong virtualenv riêng biệt, không cài đè gói apt.
