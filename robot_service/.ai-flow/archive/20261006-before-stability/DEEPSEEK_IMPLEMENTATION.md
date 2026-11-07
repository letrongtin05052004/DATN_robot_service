# DeepSeek backend implementation

- Trạng thái: `ready_for_antigravity`
- Task: DOCS safety repair ONLY. Current A/B example lists sudo systemctl stop; trap EXIT in top-level interactive shell, which can leave service stopped until user exits terminal. Wrap stop, EXIT trap, arecord, profile, noisered, soxi checks in a subshell parenthesized ( set -e; sudo stop; trap 'sudo start' EXIT; ... ), close subshell before listening commands; ensure restart happens on both success/failure immediately. Keep original WAV untouched. Correct text accordingly. No code edits.
- Vòng thực hiện: 1

## File đã thay đổi
- `docs/microphone-noise-reduction.md`

## Tóm tắt
- Sửa tài liệu A/B: bọc stop/trap/arecord/profile/noisered/soxi trong subshell để service luôn được start lại ngay khi subshell kết thúc, không phụ thuộc vòng đời shell tương tác.

## Kiểm thử
- `.> D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest Audio_service/tests/test_adaptive_vad.py Audio_service/tests/test_audio_ack_protocol.py -q`: PASS (exit 0)
