# Claude advisory từ live data — chưa implementation

Provenance: Gemini đọc `camera_server.py` publish path và raw S1; Codex đối chiếu exact7IDs/backend/tablet/observer. Claude tool aborted,0 source reads; phương án dưới chỉ trên evidence đã cung cấp. Không sửa code lúc thu data.

- ID6 S1 timeoutPUBACK2.5s×3 nhưng Pi queued/playing/played, caption tentative bị clear. BoolFalse gộp failure thật với giao chưa biết; registrylateplayed không reconcile caption/verdict. PUBACK latency network/Paho chưa chốt.
- Claude đề xuất ACKED/UNKNOWN/FAILED và late-ACK reconciliation. Đây là advisory, không ép refactor API: Gemini cần spot-check state/registry/deadline hiện có và chọn diff nhỏ nhất, chỉ thêm trạng thái nếu logic hiện tại không biểu diễn được unknown.
- Ownership dự kiến Gemini `AI ADAM/src/camera_server.py`, `AI ADAM/robot_backend.py`, tests delivery/ACK tương ứng; chốt path/ranges trong PLAN trước sửa. Flutter chỉ khi chứng minh backend events đúng mà client sai; hiện client clear theo backend, chưa có bằng chứng lỗi Flutter độc lập.
- Acceptance: timeoutPUBACK nhưng PiACK đến trong bounded delivery window không clear subtitle sai; không republish/play trùng; delivered text/subtitle/verdict khớp; true rc/payload failure/noACK vẫn bounded và PARTIAL, stale/duplicateACK không resurrect canceled segment. Không đổi deadline bằng phỏng đoán hoặc nới guard.
- Tests fakeclient/clock: latequeued/played trướcfinalize; timeoutnoACK; rc lỗi/retrycùngID; duplicatequeued/played; lateplayed saufinalize audit rõ không phát lại. Final verification Codex/Gemini và rerun acoustic3scenario trên code mới.
- Trong lượt hiện tại S2/S3 nội dung/audio/subtitle đạt scenario synthetic. Human/multi-person/face/timer chưa kiểm. Chi tiết data `artifacts/e2e_la1_live_20261013_1301/REPORT.md`.
