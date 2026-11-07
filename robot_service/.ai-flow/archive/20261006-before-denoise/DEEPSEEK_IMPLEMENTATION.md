# DeepSeek backend implementation

- Trạng thái: `ready_for_antigravity`
- Task: Repair only two new tests in test_adaptive_vad.py. pytest: TestMicGainScaling NameError np undefined; module imports numpy as _np. Use _np, ideally assert actual I2SMicrophoneRecorder.process_input_pcm scales ordinary PCM by config.MIC_GAIN 1.1 and remains below clip, with pyaudio mock. TestContinuousIdleAdaptation feeds constant speech_level ten times; VAD correctly rejects steady noise due min speech variation. Feed three varied quiet-speech levels above adapted threshold (e.g. +120,+260,+180 RMS), assert trigger. Do not weaken noisy→quiet adaptation assertions, don't change production/config/test_mic_record, run assigned pytest.
- Vòng thực hiện: 1

## File đã thay đổi
- `Audio_service/tests/test_adaptive_vad.py`

## Tóm tắt
- Repair two tests in test_adaptive_vad.py: use _np instead of np and assert real I2SMicrophoneRecorder.process_input_pcm gain scaling with pyaudio mock; fix TestContinuousIdleAdaptation to feed varied quiet-speech levels above adapted threshold instead of constant level.

## Kiểm thử
- `.> D:/robot_service/AI ADAM/venv/Scripts/python.exe -m pytest Audio_service/tests/test_adaptive_vad.py Audio_service/tests/test_audio_ack_protocol.py -q`: PASS (exit 0)
