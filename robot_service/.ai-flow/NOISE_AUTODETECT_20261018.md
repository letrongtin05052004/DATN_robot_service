# Kiểm chứng auto detect nền ồn

Amendment77: gainAdam/peerhiệnhành0.65, mic1.1, confighashD3BD0ACB343038BF26598E56E9DF39F63F71A1851AB318506B3A50F9A3BEFEF8. Nạp13:22, AudioPID1795active/MQTTactive. Noise floor/threshold13:27thíchnghi208/626; không đổiVADconstants. Các mức0.6/0.8bên dưới làevidencecũ,khôngcấuhìnhhiệnhành.

AdaptiveVADTracker được khởi tạo không điều kiện ở I2SMicrophoneRecorder.__init__; record_phrase gọi feed_idle_chunk cho mọi khung chờ giọng, không phải chỉ calibrate lúc startup. Trong phrase giữ ngưỡng, không học người nói thành noise. Khi Adam phát, mic mute và cooldown hiện có giữ nguyên.

Live18/10: floor62/threshold187; floor91/274; floor57/180; floor145/436. Các log đủ xác nhận thích nghi nền liên tục khi nghe, không đủ phân loại nguồnngười/TV/quạt. Không gọi RMS dBFS là dB SPL đã hiệu chuẩn.

GPT pytest Audio_service/tests/test_adaptive_vad.py -q --tb=short:59PASS/6subtests, artifacts/session_context_20261018/pytest_noise_adaptation76.log. Pi/local hashes trùng: audio_hardware52A18446B6EC47AEE84E162DD6B31E23257051E5362E339A44209F317ACB9EFC; config93E5A0FAE622A1B6A8F62F60062158764679423EFD73609348546EB833CE24C8. Audio PID1634active, MQTTactive. Không cần deploy/thêm tầng auto detect mới; không đổi VAD/timer/SoX. E2E thuật ngữ vẫnOPEN; lượt0.6 cuối PLCmiss→rawTâyĐô, SCADAmiss→StaderHTEC; rawrecall đúngTâyĐô là archivePASSriêng nhưngkhông overallintentPASS. Tiếp tục sourcechuẩn0.8.
