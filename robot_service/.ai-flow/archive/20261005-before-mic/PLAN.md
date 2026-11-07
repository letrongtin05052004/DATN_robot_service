# PLAN

## Evidence đã xác nhận

- Câu hỏi mẫu đã khớp taxonomy và router hiện có test chọn DeepSeek; chuỗi người dùng nghe là `OUTPUT_LANGUAGE_FALLBACK`, không phải `SAFE_REFUSAL_RESPONSE`. Cần khóa regression xuyên `stream_answer` -> provider call -> output language validation, không nới scope guard.
- SSH Pi hiện hành: `pi5@192.168.1.144`. Chỉ có một process `/home/pi5/Audio_service/main.py`.
- Journal Pi cho thấy cùng `message_id` được backend gửi nhiều lần và có lúc `Starting playback` lần 2. Pi gửi `queued` rồi `playing`; backend waiter có thể đọc `playing` nhưng hiện chỉ coi `queued/played` là delivery success. Sau `failed`, cả backend lẫn Pi cho phép replay cùng ID.
- ALSA từng báo `Device or resource busy`; retry bên trong một lần gọi `play_audio_bytes` là hợp lệ vì chưa bắt đầu phát. Retry lại toàn message sau khi đã giao cho player là nguồn rủi ro phát lặp.

## Ownership và thứ tự

Toàn bộ implementation là backend/Audio_service track do DeepSeek sở hữu. Codex chỉ điều phối và verification. Không có Flutter/Antigravity track.

### Batch 1 - API routing và output language guard

- `AI ADAM/src/language_policy.py`
- `AI ADAM/tests/test_vietnamese_language_policy.py`
- `AI ADAM/tests/test_scope_routing.py`
- `AI ADAM/tests/test_deepseek_tts_delivery.py`

Yêu cầu: thêm regression cho đúng câu hỏi mẫu, provider được gọi đúng một lần, câu trả lời tiếng Việt chuyên môn có thuật ngữ/acronym hợp lệ không bị thay bằng fallback. Giữ reject corpus ngoại ngữ/mixed. Chỉ sửa policy nếu test chứng minh false positive; không hard-code câu hỏi/câu trả lời.

### Batch 2 - delivery/ACK state machine at-most-once

- `AI ADAM/src/camera_server.py`
- `AI ADAM/tests/test_audio_delivery_reliability.py`
- `Audio_service/main.py`
- `Audio_service/tests/test_audio_ack_protocol.py`

Yêu cầu: `queued`, `playing`, `played` đều xác nhận Pi đã nhận ownership và dừng retransmit. `failed` là terminal cho lần publish hiện tại, không tự retransmit cùng ID. Phía Pi đánh dấu ID đã bắt đầu/attempted trước khi gọi player; duplicate/reconnect/retry cùng ID chỉ re-ACK trạng thái, không enqueue/phát lần hai. Giữ retry ALSA nội bộ trước khi audio bắt đầu và bounded cache. Thêm log có `message_id`, transition và quyết định duplicate để đối chiếu hai đầu.

## Không làm

- Không đổi voice-query/session lifecycle đã ổn định.
- Không sửa Flutter, TTS segmentation, taxonomy scope hoặc prompt chuyên gia nếu không có test fail trực tiếp.
- Không biến delivery thành timeout dedup theo transcript.

## Acceptance criteria

- Câu "Cơ điện tử và tự động hóa khác nhau như thế nào?" được scope allow, gọi provider đúng một lần và trả nội dung tiếng Việt, không thành `OUTPUT_LANGUAGE_FALLBACK`.
- Provider empty/error vẫn đi fallback hiện hữu; input/output ngoại ngữ và mixed đáng kể vẫn bị chặn.
- Backend không publish lại khi nhận `playing`; `failed` kết thúc publish với false thay vì replay cùng ID.
- Pi chỉ gọi `play_audio_bytes` tối đa một lần cho mỗi `message_id`, kể cả duplicate tới lúc queued, playing, failed, played hoặc sau delay/reconnect trong cùng process.
- ID khác vẫn phát bình thường; cache bounded; legacy raw payload giữ tương thích hiện hữu.
- Local tests PASS, không có thay đổi ngoài ownership.
- Deploy đúng các file Audio_service lên Pi, restart `audio-service.service`, xác nhận đúng một process.
- Pi smoke: publish lặp cùng test `message_id`, journal chỉ có một `Starting playback`; ACK lifecycle không làm backend retry. Sau đó chạy câu hỏi mẫu qua runtime và xác nhận provider route + một answer + mỗi segment một playback.

## Validation commands

```text
D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest tests/test_scope_routing.py tests/test_vietnamese_language_policy.py tests/test_deepseek_tts_delivery.py -q
D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest tests/test_audio_delivery_reliability.py -q
D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest ../Audio_service/tests/test_audio_ack_protocol.py -q
D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest tests/test_voice_listener_dedup.py tests/test_voice_query_lifecycle.py tests/test_scenario_distribution_and_voice.py -q
python .cursor/skills/deepseek-codex-helper/tests/test_invoke_deepseek_helper.py
git diff --check
```

## Runtime verification

```text
ssh -o BatchMode=yes -o UserKnownHostsFile=.ssh_known_hosts pi5@192.168.1.144 "systemctl is-active audio-service.service; pgrep -af '/home/pi5/Audio_service/main.py'; journalctl -u audio-service.service -n 200 --no-pager"
```

Deployment/restart chỉ thực hiện sau khi local tests PASS; sao lưu file Pi trước khi copy và không thay đổi cấu hình ngoài các file ownership.
