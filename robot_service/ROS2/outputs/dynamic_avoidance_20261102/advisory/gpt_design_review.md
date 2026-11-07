PASS — chỉ cho thiết kế, chưa phải production/navigation PASS.

Review độc lập gpt6: vòng đầu yêu cầu làm rõ hợp đồng trục/commit và assertion chủ động/tốc độ. Bản cập nhật đã bổ sung điều kiện xác nhận chuyển động, thứ tự ưu tiên trục, vòng đời commit, kiểm tra lane; assertion độ lệch ngang/tiến độ; phân pha tốc độ trước khi chạy và INCONCLUSIVE khi thiếu state.

Giữ đúng SpeedLimit=0 nghĩa bỏ cap, body envelope, phân biệt stale forecast với sensor thật, phạm vi ROS2 và giới hạn bằng chứng. Ngoại lệ tốc độ còn chờ người dùng duyệt. Chưa sửa production hay chạy lại navigation Gazebo/RViz.

Lead đã loại khỏi phương án: quy soft cloud thành tường hard, xóa body khi người dừng, suy Home phải về (0,0), suy guard limit=0 là dừng. Không dùng các lời giải thích đó làm root cause.
