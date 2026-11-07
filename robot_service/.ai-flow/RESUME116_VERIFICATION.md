# verification116 — focused PASS; full đang chạy

DeepSeek native115 baseline41PASS; Codex heldouts4FAIL1PASS: cross-event backwards/overlap, blank Word, empty rich event. DeepSeek116 giữ prev_end toàn recognition, từ chối blank Word/empty event. Codex46PASS1.41s (pytest_native116_focused.xml). Không sửa tests/oracles app. Gemini review chỉ evidence, chưa chạy shell thành công.

Native rich API same-WAV actual: PLC114 3.172s `Khi bác sĩ dùng để làm gì?`, actual dùng offset6400000ticks=.64s. Python1121.875s `Thái Tan dùng trong robot như thế nào?`, cùng boundary. API exact4keys, Word/Offset/Duration bounds/order verified, complete_eof True. Probe `probe_rich116.py`, self-check PASS. Không E2E, nhận thuật ngữ vẫn chưa fix. Native115/116 chưa nạp runtime mới. Backend OFF, MQTT/audio giữ0.65.

Full1162540PASS132subtests4oldskips177.42s, exit0, XML pytest_resume116_full.xml. Native source SHA2564CB219476AB1E484303EEC53C665C6EE97140C2E5475668D6E8B9D0A75D0E0B6. AllG01–G12 OPEN, không complete. Helper117 budget6s chung fullvi+headEnglish; integration118 phải term-only spokenconfirm, không tạo Azure transcript toàncâu giả.
