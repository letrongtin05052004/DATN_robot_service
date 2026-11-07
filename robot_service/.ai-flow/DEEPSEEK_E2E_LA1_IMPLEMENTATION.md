# DeepSeek non-backend — E2E LA1 evidence parser

## Batch acoustic foreground — iteration25

- File mới `tools/e2e_la1_acoustic_run.py`: reuse runner, SSH/SCP pinned, nguồnvolume1.5 không đổi config, probe trước playback, S2atempo0.8 và rendered18–25s; foreground từng scene/retain logs không replay. SYNTHETIC/COLLECT_ONLY.
- Codex thực phát S1 trực tiếp rồi S2/S3 qua wrapper; raw backend/voice/journal/full tabletlogcat và ảnh lưu `artifacts/e2e_la1_acoustic_20261013_1210`.
- Worker sửa metadata gain/rawSTT cho tương lai, không rewrite original trial data; ghi limitation early19poll. Self-check cuối Codex tự chạy `self-check OK`, diffcheck exit0. Không sửa backend/app.

## Batch live observer — 13/10/2026

Ownership bổ sung `tools/e2e_la1_live_capture.py` theo PLAN: ghi MQTT WAV nguyên gốc/metrics và metadata ACK/output, poll status read-only, không sửa app. Live capture chưa chạy vì backend restart bị policy chặn. Codex đã yêu cầu sửa status-diff bị mất from/to, reject PCM truncated và giới hạn metadata/arguments trước bàn giao. Không coi tool self-check là E2E PASS.

DeepSeek đã sửa đủ các điểm trên; Codex chạy lại `& 'AI ADAM/venv/Scripts/python.exe' tools/e2e_la1_live_capture.py --self-check`: `self-check OK`. Capture chỉ hỗ trợ evidence, chưa dùng trên broker/live. Không thay validation ACK/subtitle/answer của verifier.

Phase `repair`, iteration 23. Ownership: chỉ `tools/e2e_la1_evidence.py` (mới) và file báo cáo này.
Không sửa backend/Flutter/config/runtime; chỉ đọc log lịch sử.

## File đã đổi

- `tools/e2e_la1_evidence.py` — parser offline read-only, stdlib only.

## Nội dung đã làm

- `--voice`/`--backend` nhận `.log/.jsonl` **chỉ trong** `log/` và `artifacts/` của workspace (trust boundary, chặn path ngoài/đuôi lạ, exit 2).
- Trích: Received có timestamp (thiếu timestamp giữ `unknown`), `TURN EVIDENCE`, `ANSWER EVIDENCE`, `voice_query accepted/rejected (busy/pending)`, guard `[Output Guard] provider/passed/detail`, published/ACK `msg_id`/`status`.
- Cờ `voice.tail_split` ghép đuôi câu bị `busy/pending` vào turn gần nhất + `gap_seconds` (mặc định cửa sổ 10s, `--tail-window`).
- Output JSON stdout; luôn `claims_e2e_pass=false`, `verdict=null`, `evidence_kind=historical_log_parse` — **không** kết luận E2E PASS từ log.
- Đọc theo dòng, trần byte mặc định 32 MiB (`--max-bytes`), ghi `read_stats.truncated`.
- `--self-check` assert-based: main turn 10:27:17 vs đuôi `và vì sao` bị busy/pending 10:27:20 (cách 3.0s), Received thiếu timestamp = `unknown`, guard False + published/ACK parse, chặn path ngoài phạm vi.

## Lệnh và kết quả

- `& 'AI ADAM/venv/Scripts/python.exe' tools/e2e_la1_evidence.py --self-check` → `self-check OK`, exit 0.
- `& 'AI ADAM/venv/Scripts/python.exe' tools/e2e_la1_evidence.py --voice log/voice_listener.log --backend log/backend_stdout_e2e_la1.log` → JSON: received 6495, turns 177, answers 73, rejected 514, accepted 1565; guard gồm `unsupported_institutional_claim` (False) và `approved_domain_knowledge`/`overlap_grounded` (True); published 17, ACK 51 (queued/playing/played), `playback_complete` gồm 4/4 segment của turn S2.
- Tail đã kiểm: turn `turn_1791862037616` + `và vì sao` gap `1.0s`; turn `turn_1791861441332` + `và vì sao` gap `0.0s`.
- Trust boundary: `--voice 'AI ADAM/src/assistant.py'` và `--voice 'C:/Windows/win.ini'` → exit 2, bị từ chối.
- `read_stats`: voice 7955419 bytes, backend 53841 bytes, `truncated=false`.

## Acceptance criteria đã xử lý

- Parser tối thiểu, stdlib, offline, read-only, không sửa app/config/Flutter.
- `--self-check` pass; đuôi busy/pending cách main 3s được phát hiện; timestamp thiếu giữ `unknown`; không tự nhận E2E PASS.

## Blocker/rủi ro

- Backend S1/S2 vẫn thuộc Gemini; tool Gemini `aborted`, chưa có coding hợp lệ. Parser này độc lập, không mở khóa backend.
- Tail split chỉ suy đoán ghép turn gần nhất theo timestamp; nếu log không có marker session ở packet thì không thể khẳng định nguyên nhân VAD — đúng như PLAN `ponytail:`.
- Chưa chạy `--voice` từ ngoài workspace test khác; không deploy, không commit.
