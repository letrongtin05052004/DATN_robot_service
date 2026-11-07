# repair132 — evidence và phép kiểm

## Xác minh 19/10/2026

- Pi192.168.1.175: SSH pinned thành công; mosquitto/audio-service active. Không backend/physical_pair/live_capture Python local. Không stop/restart service.
- Tablet5200488e4fd8b481: ADB device, com.example.apptest version1.0.16 code23.
- Backend Python3.12.10/native Azure/SpeechRecognition import OK; bốn hash app khớp HANDOFF131. Dirty tree có sẵn, giữ nguyên cả staged files và database.
- Observer input_0001.wav timestamp12:34:49.445348Z =19:34:49.445348+07,148524bytes,PCM16 mono16k,4.64s; khớp listener19:34:49 Received148524bytes. Không clipping; RMS409.07/peak3784.
- input_0002.wav19:35:09.654185+07 khớp raw recall; input3/4 sau hai turn, không gán vào câu AI.

## Native Azure cùng WAV — live diagnostic, không E2E

Lệnh repo root: `AI ADAM/venv/Scripts/python.exe -X utf8 artifacts/session_context_20261018/probe_rich116.py artifacts/session_context_20261018/capture131_envrestore_ai2/input_0001.wav artifacts/session_context_20261018/capture131_envrestore_ai2/input_0002.wav artifacts/session_context_20261018/capture131_envrestore_ai2/input_0003.wav artifacts/session_context_20261018/capture131_envrestore_ai2/input_0004.wav`.

- WAV1:3.656s,valid=true,complete_eof=true,vi-VN, transcript **AI giúp robot nhận dạng vật ra sao?**. Word ticks: AI offset2000000 duration3600000; giúp5600000/1600000; robot7600000/4000000; nhận11600000/2400000; dạng14000000/3600000; vật17600000/2000000; ra19600000/1600000; sao?21200000/4000000.
- WAV2:2.078s,valid=true,complete_eof=true,vi-VN, **Câu đầu tiên mình hỏi là gì?**.
- WAV3:4.469s,null/valid=false. WAV4:1.625s,null/valid=false. Không diễn giải null là silence đã xác nhận.

Google live131 bỏ AI+giúp+robot dù cùng WAV chứa đủ evidence để native nhận cả ba từ. Evidence phản bác giả thuyết prefix bị cắt hoàn toàn khỏi WAV; chưa chứng minh chất lượng âm học hoàn hảo hoặc người nghe trực tiếp đã thẩm định.

Journal: mic resumed19:34:43, flush xong19:34:44, voice detected19:34:45, package19:34:49. Không sửa VAD/gain/timer/IPA theo suy đoán.

## Cần phản biện trước code

Phân biệt (1) initial gate không chạy do raw thiếu device/subject; (2) native đã chạy nhưng prefix validator không cho missing device; (3) scope guard xử lý đúng raw không đủ domain nhưng thiếu clarification. Không gán AI từ raw hoặc context không có evidence. Không mở scope bằng literal câu này. Đề xuất chỉ dựa actual full Azure, exact suffix/prefix contract hữu hạn và xác nhận miệng; phải giữ pronoun/name/canonical conflict/timeout/stale/session guards.

G01–G12 vẫn OPEN. Gemini read-only agent01a1523e-d819-7b40-afa2-703528b980e6; DeepSeek advisory trước chốt hợp đồng.
