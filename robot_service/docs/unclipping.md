# Unclipping — đo loa Pi → mic Pi

Thời gian: 2026-10-12 23:30 đến 2026-10-13 00:43 (Asia/Saigon). Pi: `192.168.1.121`.

## Cách đo và evidence

- Codex tạo câu tiếng Việt bằng gTTS, chuyển `ffmpeg` sang WAV 48 kHz stereo với `volume=0.7`, phát bằng `aplay` qua `plughw:CARD=sndrpigooglevoi,DEV=0`. `audio-service` đang thu `boosted_mic` 16 kHz mono PCM16, publish WAV thật qua `robot/audio/input`. Không tiêm WAV vào MQTT.
- Probe tái chạy: `artifacts/unclipping_probe_20261012.py`. Log gộp: `log/unclipping_20261012.log`; metrics JSONL: `log/unclipping_20261012.jsonl`. WAV và log từng lượt: `artifacts/unclipping_20261012/`.
- Mẫu đối chiếu người dùng tự nói trước mic: `artifacts/test_record_pi_manual_20261012.wav`; người dùng xác nhận nghe rõ, không nhiễu nền. WAV dài 9.984 giây, RMS PCM16 `914.6`, peak `5043`, clipping `0%`, cửa sổ 100 ms p50 `850`, p90 `1281`. Direct STT nhận “alo alo 1234…”.

## So mức âm

| Lượt | Câu phát | RMS WAV mic | Peak | Clipping | Kết quả live |
| --- | --- | ---: | ---: | ---: | --- |
| run1 | “Adam ơi, em muốn tìm hiểu…” | 102 | 961 | 0% | Raw STT nhận wake; “tự hành” bị nghe “thực hành”; 2 segment ACK `played` |
| run2 | “Adam ơi, robot tự hành là gì…” | 111 | 1073 | 0% | Raw STT `UnknownValue`, retry nhận đúng câu; 2 segment ACK `played` |
| run3 | Câu run2, first-pass calibration 900/10 | 111 | 1057 | 0% | Calibrated và raw retry đều `UnknownValue` |
| run4 | Câu run2, first-pass calibration 1500/15 | 110 | 1057 | 0% | Calibrated và raw retry đều `UnknownValue` |
| run5 | Câu run1, first-pass calibration 1500/15 | 102 | 881 | 0% | STT mất wake word, câu bị bỏ qua |
| run6 | Câu run1, raw-first + bounded retry | 101 | 926 | 0% | Retry nhận wake; 2 segment ACK `queued`→`playing`→`played` |

Hai câu gTTS được phát trong cùng điều kiện loa `0.7`; WAV sau mic ổn định khoảng `101–111 RMS`, thấp hơn mẫu người dùng `914.6 RMS` khoảng **8.2–9.1 lần**. Cả mẫu tay lẫn sáu WAV mic đều **không clipping**. Mức thấp không tự chứng minh micro hỏng: nguồn giọng, khoảng cách, hướng loa/mic và độ vang khác nhau; chưa đo riêng từng yếu tố. Raw channel 1 stereo cũ không thuộc route production mono `boosted_mic`, không dùng làm verdict cho đường này.

## Hiệu chuẩn đã thử

- A/B offline trên **cùng WAV run2**: raw `112 RMS` cho `UnknownValue`; nâng bounded lên `900 RMS` cho top transcript thiếu “Adam ơi”; `1200 RMS` vẫn thiếu wake ở top; `1500 RMS`, peak `14447`, clipping `0%` cho top transcript đầy đủ wake và “robot tự hành”. Cùng WAV run3 vẫn `UnknownValue` ở raw, 900, 1200 và 1500. Tăng mức không phục hồi thông tin đã mất trong mọi lượt.
- Gemini thử first-pass digital calibration sau VAD/MQTT. Live run3–5 không cải thiện ổn định, run5 mất wake; **đã hoàn tác first-pass calibration**. Cấu hình cuối: first-pass dùng exact raw WAV; khi `UnknownValue`, chỉ retry bounded cho input yếu dưới `450 RMS`, target `1500 RMS`, gain tối đa `15`, peak guard `30000`. Mẫu người dùng `914.6 RMS` giữ raw, không bị khuếch đại. Không tăng mic gain toàn cục vì sẽ khuếch đại cả mẫu người nói trực tiếp và noise; không đổi VAD base `180 RMS`, loa `0.7`, ALSA, MQTT, hardware.
- Run6 sau hoàn tác: raw first-pass `UnknownValue`, retry nhận “A Đam ơi … robot thực hành” (confidence `0.89168221`); alternative có bằng chứng “robot tự hành” nên normalized query sửa thành thuật ngữ này. Pi phát 2 segment, cả hai ACK đủ `queued/playing/played`. Đường thu vẫn chỉ `101 RMS` raw; **không tuyên bố raw đã đồng mức mẫu tay**. Retry là hiệu chuẩn số cho STT, không phải sửa mức âm vật lý.

## Kiểm thử và giới hạn

- Sau patch cuối: `AI ADAM/tests`: `1318 passed, 3 skipped, 109 subtests passed`; `Audio_service/tests`: `120 passed, 6 subtests passed`; `git diff --check` không lỗi whitespace.
- Pi `audio-service` và `mosquitto` active, environment service không có `ADAM_AUDIO_LOOPBACK_TEST`; backend PC listen `8008/8765`, tablet kết nối WebSocket và foreground. Transcript/ACK run6 có trong log gộp. Không có bằng chứng phụ đề tablet hoàn chỉnh cho run6, không có live người thật 4 turn cùng session; **không ghi `PASS` E2E**.
- Backend output guard đã từ chối câu trả lời chuyên ngành của LLM trong run1/run2/run6 rồi phát fallback; lỗi chất lượng câu trả lời này tách khỏi unclipping/STT, cần review nguồn dữ liệu/guard riêng trước PASS tổng thể.
- Muốn raw TTS gần mức mẫu tay mà không khuếch đại giọng người thật: cần kiểm tra trực tiếp mức phát thực tế, hướng/khoảng cách loa–mic và nguồn TTS trong điều kiện robot vận hành; không tự đổi phần cứng hoặc gain chung từ một mẫu.

## Đối chiếu trực tiếp `test_mic_record.py` và `main.py` — 2026-10-13

- Source trên Pi và workspace cùng SHA-256 cho bốn file audio. Hai entrypoint đều dùng `I2SMicrophoneRecorder`, `boosted_mic`, 16 kHz mono PCM16, `process_input_pcm()` và `calibrate_noise()`. Bài test ghi liên tục 10 giây; service dùng VAD để đóng gói từng câu. Không có gain riêng trong `main.py`.
- Đã dừng `audio-service`, chạy nguyên `python3 /home/pi5/Audio_service/test_mic_record.py` trong `/tmp/adam_calibration_20261013`, rồi khởi lại service. Log: `/tmp/adam_calibration_20261013/manual_baseline.log` trên Pi. File mẫu gốc `/home/pi5/Audio_service/test_record.wav` không bị ghi đè; SHA-256 vẫn khớp `artifacts/test_record_pi_manual_20261012.wav`.
- Lượt mới không có người nói: test đo ambient `20 RMS` (calibration `19 RMS`), VAD `180 RMS`, WAV 9.984 s RMS `-59.73 dBFS`, peak `-46.07 dBFS`, không clipping. Service khởi lại đo ambient `18 RMS`, VAD `180 RMS`, cùng ALSA device index `5`. `audio-service` và `mosquitto` đều active, không có override trong environment service.
- Mẫu cũ có người nói: RMS `914.6`, ambient khi ấy `400`, VAD adaptive `1200`. Không thể ép mẫu im lặng hay giọng phát qua loa đồng mức giọng người thật mà không làm sai tín hiệu. Giữ bản production, gain và ngưỡng hiện tại: A/B không tìm thấy mismatch cần sửa. Chưa có A/B cùng một người và điều kiện qua hai entrypoint; không ghi `PASS` E2E.

## Giọng thử phát qua loa Pi — 2026-10-13

Nguồn gTTS “Adam ơi, em muốn tìm hiểu ngành cơ điện tử và robot tự hành”, phát qua loa Pi `plughw:CARD=sndrpigooglevoi,DEV=0` ở gain `0.7`. Lượt đầu để `main.py` thu và gửi WAV thật qua MQTT; lượt sau dừng service, dùng cùng WAV phát cho `test_mic_record.py` thu 10 giây; khởi lại service sau test. Hai lượt không đồng thời, nên chênh lệch nhỏ có thể do thời điểm phát và cửa sổ VAD.

| WAV thu | Thời lượng | RMS PCM16 | Peak PCM16 | Clipping | Nền lúc hiệu chuẩn |
| --- | ---: | ---: | ---: | ---: | ---: |
| Người dùng nói, 2026-10-12 22:37:54 +07 | 9.984 s | 914.6 | 5043 | 0% | 400 RMS, VAD 1200 |
| Giọng phát, `test_mic_record.py` | 9.984 s | 89.5 | 994 | 0% | 20 RMS, VAD 180 |
| Giọng phát, `main.py` → MQTT | 6.496 s | 100.8 | 943 | 0% | 19–25 RMS, VAD 180 |

Giọng qua loa yếu hơn mẫu người nói trực tiếp khoảng `10.2×` ở bài test, `9.1×` ở service. Hai đường thu cùng nguồn loa chỉ lệch khoảng `13%` RMS dù cửa sổ khác nhau; `main.py` không làm suy giảm xấp xỉ `10×`. Service ghi nhận voice detection `338 RMS`, active speech `0.6 s`, một MQTT packet; backend log của lượt này trống, **không phải PASS STT/E2E**. Không tăng mic gain toàn cục: mẫu người thật peak `5043` sẽ có nguy cơ clipping nếu khuếch đại `~10×`, còn các thử first-pass trước đó làm STT kém ổn định. Giữ bản production hiện tại.

Evidence: `artifacts/unclipping_20261012/run7_20261013/mic_01.wav`, `artifacts/unclipping_20261012/run7_20261013/test_mic_voice.wav`, `artifacts/unclipping_20261012/run7_20261013/pi_journal.log`, `artifacts/unclipping_20261012/run7_20261013/test_mic_voice.log`, các event `run7_20261013` trong `log/unclipping_20261012.jsonl`. Sau test `audio-service` và `mosquitto` đều active; production VAD `180 RMS`.

## Người dùng nói trực tiếp vào `main.py` — 2026-10-13 01:12 +07

Đã lưu **MQTT WAV thật** của lượt nói kế tiếp: `artifacts/user_live_20261013.wav` (SHA-256 `e65f428758aaa32994dbf6a67d7244a277911a72a7ab089a0a74514af0f6038a`). Journal Pi: `artifacts/user_live_20261013_journal.log`. Không tiêm hoặc chỉnh WAV. Mẫu đối chiếu là `artifacts/test_record_pi_manual_20261012.wav` ghi lúc 22:37:54 ngày 12/10/2026.

| Giọng người trực tiếp | Thời lượng | RMS PCM16 | Peak PCM16 | DC offset | Clipping | p90 cửa sổ 100 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Test thủ công 22:37 | 9.984 s | 914.6 | 5043 | -4.7 | 0% | 1281 |
| `main.py` 01:12 | 11.072 s | 1019.2 | 8740 | -4.5 | 0% | 1633 |

Mức RMS mới cao hơn mẫu thủ công `11.4%`, cùng định dạng 16 kHz mono PCM16, không clipping. VAD nhận giọng ở `895 RMS`, giữ `6.3 s` speech active, xuất một WAV `346 KiB` qua MQTT. Hai segment trả lời đều ACK `queued`→`playing`→`played`; service và Mosquitto vẫn active. Đây là bằng chứng đường thu `main.py` **đồng mức với mẫu người dùng**; không cần tăng gain/đổi channel/threshold. Chưa kiểm transcript, nội dung trả lời hoặc subtitle tablet trong lượt này, nên chưa ghi `PASS` E2E tổng.
