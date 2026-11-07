# Checkpoint Git — 19/10/2026

Checkpoint source/app131, tests, configs mẫu, tài liệu bàn giao repair132 và lock/freeze môi trường đã restore. Đây là bản work-in-progress: backend regression2705PASS132subtests4skip nhưng physicalAI mới FAIL; không phải release đã nghiệm thu.

Không đưa vào checkpoint mới: venv/cache, secret/config riêng, video/audio/ảnh, dữ liệu runtime/DB binary, artifacts raw. Các file này giữ trên máy, kể cả mục đã stage trước; không xóa hoặc reset staging ngoài phạm vi. Một manifest advisory có tên FACE_SESSION bị loại bảo thủ khỏi commit mới. File đã có trong lịch sử cũ không được viết lại.

Repo chưa cấu hình remote tại lúc tạo checkpoint: commit/tag local, không push hoặc tự tạo remote. Muốn backup ngoài máy cần URL repo do user cung cấp.

Mốc dự kiến `checkpoint/adam-repair132-20261019`. Xem bản cũ bằng `git show TAG:path`; cách khôi phục an toàn là `git worktree add ../robot_service_recovery TAG` vào thư mục mới, không ghi đè workspace đang có thay đổi. Không dùng reset hard/checkout đè.
