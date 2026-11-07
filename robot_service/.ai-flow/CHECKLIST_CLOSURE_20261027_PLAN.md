# Closure checklist — yêu cầu mới 27/10/2026

GPT thực thi/đối chiếu; DeepSeek review native/dependency và patch; Gemini review tablet/video/recovery và G01–G12. Agents chưa có shell, không gọi review là device test.

1. Giọng tổng hợp qua loa Pi, mic Pi thật được user chấp nhận mục nghe. Không suy từ mức volume chưa đo sang mọi giọng người.
2. Quay tablet bằng screenrecord; đo physical AV bằng camera+mic cùng capture khi tablet nằm trong webcam; không ghép audio/video tùy ý để tuyên bố sync.
3. Điều hướng DEFERRED theo user, không motor commands.
4. Native: tái hiện segfault, tìm rootcause, sửa dependency rồi import permutations và camera/service smoke.
5. Dependency: pip check sạch trong namespace ứng dụng; APT độc lập apt-get check/dpkg audit; không fake dist-info hoặc xóa gói hệ thống không liên quan.
6. Recovery: xác minh boot_id thật đổi, services/tablet reconnect, smoke sau boot. Soak cố định >=45 phút workload, log service restarts/RSS/temp/throttled/MQTT/WS. Không lấy restart service thay reboot.
7. G01–G12: giữ đúng CLOSURE79_PLAN.md, source/hash/raw evidence và semantic verdict; không đóng bằng hai case trước. Mỗi failure giữ log, sửa nhỏ và rerun. Ba phiên mới mỗi scenario khi nghiệm thu acoustic; memory >100turn, variants/noise/safety/constraints/AV đủ evidence.

Scope và acceptance do user cập nhật; ownership/env fixes GPT áp dụng trên Pi tuần tự vì subagents không shell. Giữ dữ liệu và diff lịch sử. Không chỉnh production VAD/gain/ALSA để ép PASS.

Cập nhật user: chấp nhận video tablet + log khớp từng đoạn thay phép đo độ lệch vật lý. Xem artifacts/checklist_closure_20261027/USER_ACCEPTANCE_UPDATE.md. Các gate còn lại giữ nguyên.
