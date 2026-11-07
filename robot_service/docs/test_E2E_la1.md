# Kiểm thử E2E lần 1 — 13/10/2026 (+07)

## Sửa sau live Pi .121 — 14/10: PASS logic, chưa rollout/E2E

GPT lập plan/verification; Gemini chính backend, DeepSeek coding support tuần tự, không Claude/Muse. Đã sửa tham chiếu ngành qua followup PLC/dự án + câu chốt rõ; bỏ trần3câu gây thiếuý; phân biệt phần cơ khí với ngành Cơ khí. Thêm canonical tên kỹ thuật (Pi/Arduino/ESP32/STM32/GPIO/PWM/PID/SCADA/ROS/encoder/servo); Redmi phần cứng mơ hồ hỏi lại, RedmiAndroid thật giữ nguyên; guard alternatives không làm mất số/phủ định/vế. Phụ đề có cơ chế WS client chậm chặn mouth đã tái hiện và sửa bằng concurrent/FIFO/timeout; chưa coi đây là nguyên nhân duy nhất lịch sử.

GPT full backend **1468 PASS, 3 skip cũ, 111 subtests PASS**; focused68PASS; checks độc lập và realLLM4turn đều đạt đúng phạm vi. Gemini review source/evidence PASS, không tự chạy shell. **Chưa restart/nạp hoặc phát sound/E2E thiết bị bản này**. Còn cùng user một phiên ngành → PLC/lập trình+dự án → ngành vừa khuyên, tên Pi/Redmi, phụ đề theo audio/ACK/WS/tablet. Không mở lại45s/đổi người/giọng người thật/độồn. [Báo cáo](../artifacts/post_live_repair_20261014/REPORT.md).

## E2E hội thoại Pi .121 — 14/10, 21:02–21:11

Đã nạp backend bản1435PASS, bật Vision, giọng SYNTHETIC1.0/Adam1.0, một wake/một session/năm câu hỏi. **PASS delivery24/24IDs played+completed đúng một lần**, reminder5.001s; video29137frames không thấy nháy hồng→cyan→hồng ngắn trong cửa sổ ghi được (chỉ kiểm màu, không OCR). **CHANGES_REQUIRED nội dung:** M2 bỏ phần mức lập trình/PLC; M3 không nhớ ngành đã khuyên rõ ở M1 trong cùng phiên. M4 robot độc lập/không bắt buộcMCU đạt ca quan sát. M5 câu dài giữ đủ vế, nhưng RaspberryPi bị STT thànhRedmi và đáp án sangAndroid, chưa đạt đúng phần cứng. Không sửa code giữa lượt test. Gemini tools aborted, chưa tự kiểm từ đĩa. Report [REPORT.md](../artifacts/e2e_dialogue_live_20261014_121_210144/REPORT.md). Đã dừng phát và thu; giữ backend/audio/Vision/MQTT. Không kiểm lại45s/đổi người/tiếng người thật/độồn.

## Chốt sửa hội thoại/STT14/10 — PASS code và replay, chưa rollout

Đã sửa ba nhóm: tham chiếu ngành/ngữ cảnh; phủ định thừa và khẳng định MCU bắt buộc; STT mất đầu câu dài. GPT kiểm full backend **1435 PASS, 3 skip cũ, 111 subtests PASS**. Replay WAV lỗi cũ qua Google thật giữ đủ ba vế; DeepSeek runtime thật trả lời đúng ngữ cảnh và phản biện MCU. Video cũ đã audit đủ10714frames, không đảo pink→cyan trong hai khoảng hồng ghi được; không suy rộng toàn buổi. Flutter191/1 lịch sử vẫn thiếu raw, chưa tái hiện, không tuyên bố đã sửa. **Chưa nạp bản sửa này hoặc kiểm E2E thiết bị.** Còn bước vận hành đã định: nạp backend rồi một hội thoại nối tiếp với mặt người dùng; không mở thêm checklist hoặc kiểm lại timer/đổi người đã đạt khi code liên quan không đổi. Báo cáo: [REPORT.md](../artifacts/dialogue_closure_20261014/REPORT.md).

## E2E marker bản mới14/10 — 15:57–16:07

GPT phát SYNTHETIC0.7, user cung cấp mặt; một wake/một phiên,4câu hỏi nối tiếp theo câu trả lời thật. **20/20IDs played+completed đúng một lần**, gồm socialfollowup happy sau M3. M4 reminder **5.001s** sau completed cuối. GPT chạy audit đọc raw, Gemini review độc lập; code/runtime không đổi giữa test. **PASS marker/delivery lượt này**, không hồi tố cause duy nhất D5. Người dùng xác nhận chủ động rời camera làm việc riêng: đóng phiên cuối lượt phù hợp tình huống này, không ghi lỗi nhận diện/timer; lượt này không đo lại chính xác45s. Còn mở: phủ định thừa/ngữ cảnh và khẳng định quá tuyệt đối, M4STT chỉ còn câu cuối nên chưa kiểm đủ phản biện; Flutter191/1 lịch sử chưa tái hiện. Video đã giữ nhưng audit decoder timeout, không PASS flicker toàn video. Observer đã tự dừng, hệ thống vẫn chạy. Chi tiết/full evidence `artifacts/e2e_marker_live_20261014/REPORT.md`.

## Rollout marker14/10 — 15:50

Đã nạp backend bản sửa ACK mới runtime10604/launcher24984; app1.0.13+20 hash installed khớp local, không có Flutter diff nên không cài lại. Pi audio1913/Vision1956 hoạt động, nhận MQTT Vision thật, tablet kết nối, status idle/error rỗng/camera thấy mặt. Mosquitto Windows4960/Pi1607 giữ nguyên. Gain0.5/0.7 giữ nguyên. Report `artifacts/rollout_marker_20261014/REPORT.md`. Chưa phát giọng hay chạy E2E cho bản sửa; các mục chưa deploy bên dưới nay là lịch sử.

## Historical marker repair local14/10 — GPT thay Claude

Gemini/GPT xác nhận race terminal ACK: cache/waiters được công bố trước callback mouth đúng ID, có thể khiến fail-safe tablet xóa ID trước completed. DeepSeek thêm regression played/failed RED rồi sửa thứ tự tại backend; không sửa Flutter hoặc phát marker giả. GPT fullbackend root **1409 PASS/3 skip cũ/111 subtests**, Flutter **197 PASS**, audio **52 PASS**, analyze sạch; Gemini tựfocused **78 PASS/9 subtests**. Report/full log `artifacts/historical_marker_20261014/REPORT.md`. **Chưa deploy/restart/E2E bản sửa.** Lịch sử thiếu raw WS nên chưa khẳng định cause duy nhất của D5; lỗi Flutter 191/1 mất raw/assertion vẫn chưa tái hiện, không coi đã fix. Hai lỗi hội thoại bên dưới chưa sửa lượt này. GPT thay Claude theo useroverride; không gọi Claude/Muse.

## Bổ sung đổi người14/10 — 14:41–14:45

Đã mở phiên với mặt chủ, báo chủ rời khung/người khác đứng thay. Log ownerfalse14:42:03.920→đóng14:42:48.970=45.050s;427gaze/0ownertrue,411gaze cómặt;853Vision/0ownerID. Tablet về chờ vàng, vẫnOnline. GPT+Gemini kiểm độc lập; người dùng đã xác nhận chủ ngoài hoàn toàn camera và người khác đứng thay: PASS gate E2E đổi người cho lượt này, không còn chờ xác nhận. Report `artifacts/e2e_stranger_20261014_live/REPORT.md`. Không sửa code; hai lỗi backend mới vẫnCHANGES_REQUIRED.

## E2E vận hành sau rollout14/10 — trạng thái mới nhất

Backend11948/app1.0.13+20 đã triển khai và test giọng SYNTHETIC + mặt người dùng.8lượt/31segments played+completed; reminder5.000s sau subtitlecompletion khi camera trống; vắng chủ45.000s đóng phiên. Hai video20898frames, không tái hiện nháy nhanh qua kiểm màu và ảnh mẫu. T3reference FAIL: “thì chọn Cơ điện tử” chưa được extractor nhận; thêm lỗi câu “PLC là gì” bị rewrite/attach ngữ cảnh cũ, nguyên nhân tầng rewrite còn cần tái hiện. Chưa sửa code giữa các lượt; chưa test người khác đứng thay. Report `artifacts/e2e_operational_20261014_live/REPORT.md`. **CHANGES_REQUIRED; không dùng lượt mới để chốt hai lỗi lịch sử. Giọng người thật và testđộồn vẫn ngoài phạm vi.** Các mục chưarollout bên dưới nay là lịch sử.

## Repair local14/10 — kết quả mới nhất

Gemini đãconnect vàtựreview/test; DeepSeek coding backend theo useroverride, GPTverification. Đãfix fixtureclarify, STTconflict cân/cơ bounded, reference ngành-vừa-khuyên vàsocialfixturetiming phát hiện khi fullsuite. Fullbackend cuối1408PASS3skip109subtests; audio124PASS; Flutter197PASS/analyze0. Chi tiết `artifacts/repair_backend_20261014/REPORT.md`. **Chưa rollout/E2E mới; marker/lỗi Flutter lịch sử vẫnunknown. Giọng người thật tiếp tục GHIM để sau.** Các trạng thái blockerGemini/no-backendfix cũ bên dưới nay là lịch sử.

## Cập nhật thực tế 14/10, 12:54–13:09

`artifacts/e2e_checklist_20261014_1254/REPORT.md`: acoustic SYNTHETIC A1/A2 cùngphiên đạt4/4played/captioncompleted, hồng5.000s khi ownerfalse đạt. Đóng phiên sau45.097s ownerfalse liên tục; nhận diện người khác chờ user xác nhận thao tác do ownertrue xen kẽ trước mốc cuối. FullFlutter197PASS; fullbackend1350PASS/10FAIL fixtureclarify, chưa clear. Plan `.ai-flow/E2E_CHECKLIST_20261014_PLAN.md`; Gemini toolaborted nên chưa sửa backend lượt này. **Giọng người thật tiếp tục GHIM, để sau.** Cập nhật này ưu tiên các trạng thái chưa deploy/chưa live lịch sử phía dưới.

**CHANGES_REQUIRED.** Đã chạy ba câu hỏi qua loa Pi → mic `boosted_mic` → MQTT → STT → backend → TTS → Pi ACK → tablet. S1 sai mục tiêu; S2 mất đuôi câu; S3 đạt trong điều kiện thử. Không sửa code.

## Điều kiện

### GHIM — repair người giữ phiên/reminder, request cuối 13/10

- Local đã sửa/kiểm GPT+Gemini:228backend+19subtests PASS (2 skipped),18Vision PASS,fullFlutter192PASS trong các lượt kiểm lại/analyze sạch. Chi tiết `.ai-flow/FACE_SESSION_REPORT.md`. Lượt fullFlutter đầu191PASS/1FAIL thiếu assertion chưa tái hiện, vẫn GHIM unknown, không coi đã fix. Chưa deploy/reload nên không gán kết quả này cho runtime đang chạy.

- Timeout chốt **45 giây liên tục không thấy đúng mặt người giữ phiên**, không tính từ hoạt động hội thoại cuối; người khác không reset. Brief loss ~0.345579s trong lượt dialogue cũ không phải timeout hợp lệ.
- User xác nhận dòng hồng thỉnh thoảng nháy về answer cũ. Source tablet có branch `gaze false` restore cachedanswer; cần giữ pink xuyên brief absence cho tới new output/session end/disconnect.
- Plan mới `.ai-flow/FACE_SESSION_PLAN.md`: GPT Vision, Gemini backend, DeepSeek tablet, Claude phương án; chỉ local logic lượt này. Chưa restart/deploy/E2E, MQTT giữ nguyên.
- **GHIM E2E khuôn mặt** lượt sau user+GPT: owner rời0.35s/44s/45s; đúngowner quay lại reset; người lạ đứng thay không giữ phiên; nhiều mặt/restart/ảnh mờ không tự bind. Kiểm trực tiếp text+pink xuyên absence và state closed/vàng cam khi hết45s.
- **GHIM giọng người thật** vẫn deferred riêng; synthetic sound+realface không thay humanvoice PASS. Accuracy same-face, pose/light và FPS Vision mới chưa xác nhận từ mocks/native smoke.


- Pi `192.168.1.121`: `audio-service`, `mosquitto` active. Backend PC lắng nghe `8008/8765`, tablet `com.example.apptest` foreground. `systemctl show audio-service -p Environment` chỉ có `PYTHONUNBUFFERED=1`: mode loopback thử nghiệm đã tháo; ba lượt dưới đây chạy production.
- Tăng **riêng nguồn giọng phát câu hỏi** lên `volume=1.5`, phát qua `plughw:CARD=sndrpigooglevoi,DEV=0`; không đổi gain mic, VAD `180 RMS`, channel, routing, MQTT, phần cứng hoặc âm lượng TTS Adam. Lượt cũ phát S1 với nguồn `0.7` không thu thành câu hỏi. Giọng loa tổng hợp không thay kiểm thử người nói thật.
- Đối chiếu giọng người thật: `test_mic_record.py` ngày 12/10 lúc 22:37 RMS `914.6`, peak `5043`, clipping `0%`; `main.py` ngày 13/10 lúc 01:12 RMS `1019.2`, peak `8740`, clipping `0%` (`docs/README.md`). WAV thu ở **test-mode** với nguồn loa lớn: S1/S2/S3 RMS `1656.4`/`1772.9`/`1625.8`, peak `11308`/`13722`/`10595`, clipping `0%`. Khác nguồn và cửa sổ thu; không gán chỉ số này cho giọng người hay WAV production.

## Checklist production

| Kịch bản | Mic/MQTT/STT | Nội dung | TTS/Pi ACK | Tablet | Tổng |
| --- | --- | --- | --- | --- | --- |
| S1 — so sánh Cơ điện tử và Điều khiển/Tự động hóa, việc làm | ✓ STT đúng ý; confidence `0.94535106`; session `session_20261013_102427_c495ed0e` | ✗ DeepSeek sinh khẳng định thể chế không đủ nguồn; guard `unsupported_institutional_claim`; Adam nói “ngoài phạm vi” thay vì so sánh | ✓ 2/2 segment `played` | ✗ Chưa xác nhận chữ từ frame production; ảnh test-mode hiện fallback | ✗ |
| S2 — HS lớp 12 chọn Cơ khí/Chế tạo máy/Cơ điện tử khi thích thiết kế, AI, robot | ✓ STT đúng ý; confidence `0.94535094`; session `session_20261013_102717_9d6dd18a` | ✓ Đề xuất Cơ điện tử và đối chiếu; ✗ VAD tách “và vì sao” thành packet riêng, backend từ chối `busy/pending` | ✓ 4/4 segment của turn chính `played` | ✓ Có nội dung, `artifacts/e2e_la1_prod_s2_tablet_late.png` | ✗ mất đuôi câu |
| S3 — tân SV hỏi Văn phòng Giáo vụ Khoa Cơ khí | ✓ STT đúng; confidence `0.945351`; session `session_20261013_102829_9aa06d7f` | ✓ `sqlite_tool` và guard pass; Phòng `X03.01A`, Nhà X, Lầu 3 | ✓ 1/1 segment `played` | ✓ Đúng nội dung, `artifacts/e2e_la1_prod_s3_tablet.png` | ✓ trong điều kiện thử |

Pi journal: S1 nhận `353.0 KB` lúc 10:24:24, trả fallback lúc 10:24:43; S2 nhận `473.0 KB` lúc 10:27:13, tách thêm `97.0 KB` lúc 10:27:16, trả lời lúc 10:27:42; S3 nhận `399.0 KB` lúc 10:28:26, trả lời lúc 10:28:36. Log backend ghi `played` đủ 2/4/1 segment. S1 còn một gói nhiễu `93.0 KB` sau câu trả lời và lượt hỏi lại; không tính thành công. MQTT subscriber S1 production bắt packet trước câu hỏi, nên **không** dùng `/tmp/e2e_la1_prod_s1_mic.wav` để tính RMS câu hỏi.

## Bằng chứng và giới hạn

- Log: `log/voice_listener.log` (`TURN EVIDENCE`, `ANSWER EVIDENCE`, `ROBOT ANSWER`), `log/backend_stdout_e2e_la1.log` (provider, guard, ACK), journal `audio-service` trên Pi. Video production: `artifacts/e2e_la1_prod_s1_tablet.mp4`, `artifacts/e2e_la1_prod_s2_tablet.mp4`, `artifacts/e2e_la1_prod_s3_tablet.mp4`. Ảnh S1 test-mode `artifacts/e2e_la1_s1_loud_tablet_40s.jpg` xác nhận fallback; chưa trích frame production S1 để xác nhận nguyên văn phụ đề, nên không khẳng định nguyên văn từ video đó.
- WAV test-mode: `artifacts/e2e_la1_s1_loud_mic.wav`, `artifacts/e2e_la1_s2/mic.wav`, `artifacts/e2e_la1_s3/mic.wav`. Nguồn so sánh `AI ADAM/data/seeds/automation_vs_mechatronics.md` còn `PENDING_REVIEW`, không coi là dữ kiện IUH chính thức. Địa chỉ phòng có trong `AI ADAM/src/init_database.py` và DB đã duyệt.
- Chưa kiểm mặt/người, giọng nhiều người và môi trường thực. 9router không có `cx/gpt-6.1-sol` trong lần này; Gemini 3.8 Flash High review evidence, DeepSeek thực chạy backend S1/S2. Verdict dựa log trực tiếp, không dựa suy đoán model.

## Kế hoạch xử lý — chưa làm

1. Nhờ chủ nội dung duyệt nguồn hai ngành; tái hiện S1 qua retrieval, DeepSeek, guard. Sửa dữ kiện/cách diễn đạt đúng nguồn, **không hạ guard**. Đạt khi trả so sánh và việc làm có căn cứ, không fallback.
2. Tái hiện S2 với các khoảng ngắt, giữ WAV/mốc VAD. Sau khi xác định nguyên nhân, ghép đuôi câu hoặc chờ hết phát ngôn trước `busy/pending`; không đổi threshold theo phỏng đoán. Đạt khi “và vì sao” được trả lời trong cùng turn.
3. Chạy lại ba kịch bản với người nói trực tiếp, đối chiếu RMS/peak với mẫu `914.6`/`1019.2`, kiểm STT, nội dung, ACK, phụ đề theo session ID và clipping. Chỉ ghi `PASS` E2E tổng khi cả ba đạt; giữ production hiện tại cho tới khi có bằng chứng cần chỉnh.

## Continuation 13/10/2026 — code local đã sửa, E2E chưa `PASS`

Phân công: GPT6 context; Claude phương án; Gemini toàn bộ backend/Pi config; DeepSeek parser evidence ngoài backend; Codex kiểm cuối. Coding tuần tự. Các kết quả bảng production ở trên vẫn là lượt cũ, không đổi thành PASS bởi tests.

### Nguyên nhân và sửa

- **S1:** `AI ADAM/src/assistant.py` vừa inject ba ngành IUH vào domain prompt không có sources, vừa dùng `_verified_majors_correction` ghi đè câu so sánh chung. Gemini thay bằng hướng dẫn so sánh chuyên môn tham khảo và không inject correction định chế trong domain knowledge. Guard và source pending không đổi; không tự duyệt seed.
- **S2:** Codex đọc journal Pi bằng SSH host-key pin. `10:27:13`: `Max speech duration reached (15.0s). Packaging WAV...`, publish473KB, phát hiện speech tiếp ngay. `10:27:16`: phrase3.1s active0.9s, publish97KB. `thinking`/mute chỉ lúc10:27:17. Vì vậy nguyên nhân split của lượt này là **trần capture15s**, không phải silence/VAD threshold suy đoán. Gemini đổi riêng `Audio_service/config.py` MAX_SPEECH_DURATION lên30s, giữ silence2.2s, VAD180 RMS, gain/ALSA/MQTT. Không thêm queue coalescing/4s latency.
- Tests mới: `AI ADAM/tests/test_e2e_la1_regressions.py` (3); `Audio_service/tests/test_phrase_duration.py` (4). WAV recorder giả lập câu18s có WAV20.448s/active18.048s; câu >30s vẫn bounded, stop/silence cũ giữ nguyên. Đây không phải người nói thật.
- `tools/e2e_la1_evidence.py` do DeepSeek viết: parser historical offline, self-check, không tự verdict E2E. Đối chiếu S2 rejected tail lúc10:27:18 với turn chính10:27:17 (gap1s); packet receive gap trong Pi là3s, hai mốc khác nhau.

### Codex tự chạy verification

- Full backend: `1321 passed, 3 skipped, 109 subtests passed`.
- Full audio: `124 passed, 6 subtests passed`.
- Targeted backend: `152 passed, 1 skipped`.
- Flutter audio/subtitle events: `33 tests passed`.
- Parser `--self-check`: PASS; `git diff --check`: exit0.
- Mutation config15s chỉ trong process test làm regression18s fail đúng mong đợi; config/source thật vẫn30s. Guard vẫn reject fabricated IUH claim, comparison giả lập đi hết pipeline.

### Chưa đóng

Chưa deploy/restart: Pi vẫn MAX15, PC backend PID18700 vẫn process cũ. Chưa có acoustic/human S1/S2/S3 mới, STT full tail, ACK played và subtitle completed mới. Theo giới hạn pipeline `codex-antigravity-orchestrator`, dừng trước deploy để xin chỉ định riêng; cần người nói trực tiếp cho gate cuối. **CHANGES_REQUIRED**, không khẳng định robot production đã clear.

Bàn giao: `.ai-flow/GEMINI_E2E_LA1_IMPLEMENTATION.md`, `.ai-flow/DEEPSEEK_E2E_LA1_IMPLEMENTATION.md`, `.ai-flow/REVIEW.md`, `.ai-flow/PLAN.md`. Claude nhận gate chưa đóng để đưa phương án rollout/verification tiếp theo.

## Rollout sau khi cấp quyền — 13/10/2026 11:52 (+07)

Pi đã deploy config cap30 qua SSH/SCP pinned, chỉ cap/comment khác bản runtime cũ. Backup `/home/pi5/Audio_service/config.py.pre_la1_20261013`; SHA256 bản mới khớp local `7acfbdae512a033e0bb2d026fa08f4373150309e36736832fe546c00bf1a0a38`. `audio-service` PID3625 active, boosted_mic16kHz mono, noise12 RMS, VAD180; silence2.2/mic1.1/speaker0.7 giữ nguyên, loopbackFalse.

Backend restart bị tool policy chặn trước execution; PID18700 còn giữ8008/8765, launcher chaPID25504. Không thử vượt chặn. Người dùng cần restart backend thủ công, sau đó kiểm người thật S1/S2/S3 và lưu WAV/STT/turn/answer/ACK/subtitle mới. Quyền rollout đã có; blocker hiện tại là công cụ restart và human evidence, không phải thiếu quyền. **CHANGES_REQUIRED** vẫn giữ.

## Acoustic E2E mới — 12:17–12:21, 13/10/2026

Người dùng đã dừng backend cũ; khởi backend mớiPID14932, MQTT/tablet nối thành công. Phát giọng gTTS qua loa Pi→mic production thực, nguồn1.5, Adam0.7 giữ nguyên. **SYNTHETIC, không người nói trực tiếp.**

- S1: rawSTT đầy đủ .94535094; vẫn hỏi lại “tên ngành cụ thể” do deictic cold-session route (“hai ngành này”) trước LLM. FAIL nội dung.
- S2: nguồn21.863625s, Pi một phrase26.2s/820KB; rawSTT chứa “và vì sao” .93022436, không split15s. Nội dung vẫn fallback: correction ba-ngành ở domain_synthesis tự tạo institutional IUH claim rồi guard reject. FAIL nội dung; không hạ guard.
- S3: STT .94535124, sqlite_tool/guard pass, đúng X03.01A/NhàX/Lầu3 và ảnh tablet. STT25s vượt collector19poll; log giữ bổ sung xác nhận lượt hoàn tất, không coi JSON0ACK sớm là lỗi runtime.
- Cả5/5 segments (2/2/1) có queued/playing/played và tablet Subtitle completed với đúng IDs mới. Chưa có raw mic WAV metrics, không lấy journal chunk RMS thay toàn WAV. Sources pending vẫn pending.

Báo cáo/data chi tiết: `artifacts/e2e_la1_acoustic_20261013_1210/REPORT.md`; ảnh `S1_speaking.png`, `S3_completed.png`; raw voice/backend/journal/tablet logs từng run. Claude nhận lỗi S1/S2 lập phương án tiếp; backend/tests tiếp tục thuộc Gemini. **CHANGES_REQUIRED**, iteration25.

## Repair26 từ data — 13/10/2026, chưa reload runtime

- Live API diagnostic trước fix: S1 không gọi DeepSeek, resolver hỏi lại dù đã nêu hai ngành. S2 DeepSeek có trả lời; backend tự thay bằng correction IUH thiếu nguồn rồi guard reject. Raw còn gộp/thay ngành nên sửa prompt riêng. Evidence `artifacts/e2e_la1_repair_20261013/provider_before.json`.
- Gemini sửa3hunk assistant: tên ngành trong câu có ưu tiên sau safety; không correction IUH trong domain synthesis; prompt phân biệt Cơ khí/Chế tạo máy/Cơ điện tử, AI/robot là sở thích. Giữ guard/official sources/audio/Flutter.
- Test cũ đòi tự sinh danh sách IUH ở domain sources-cleared được tách theo phương án Claude: claim IUH phải reject, generic không gắn trường, official grounded correction vẫn kiểm. Không coi fake sai nghĩa là đúng.
- Codex kiểm độc lập: full backend **1332 passed, 3 skipped, 109 subtests passed**; targeted **177 passed, 65 subtests passed**; audio **124 passed, 6 subtests passed**; Flutter events **33 passed**; acoustic runner self-check/diff check exit0.
- API thật sau sửa S1/S2 calls1, raw=final, guard pass. S1 trả đủ khác biệt kiến thức/việc làm; S2 so ba lựa chọn riêng và khuyên Cơ điện tử có lý do. S2 còn disclaimer trường dư. Exact output `artifacts/e2e_la1_repair_20261013/provider_after.json`; đây là isolated fixture/no audio, mỗi câu một mẫu.
- PID14932 vẫn backend12:10:09 bản cũ. Cần đóng thủ công vì process-stop tool bị chặn; không bypass/khởi shadow chung MQTT. Sau reload mới chạy acoustic đủ STT/fulltail/answer/ACK/subtitle với logs mới và chờ STT muộn. Human/WAV mic gate còn thiếu. **CHANGES_REQUIRED**, không gọi production đã clear. Kế hoạch `.ai-flow/E2E_LA1_REPAIR_26_PLAN.md`; kiểm cuối `.ai-flow/REVIEW.md`.

## Bản mới đã nạp, acoustic data mới — 13/10/2026 13:13–13:20

- Dừng backend14932/launcher3616, giữ MQTT5808; backend source repair26 mới PID19960. Pi audio-service4197 restart, hashes main/audio_hardware/config khớp local; MQTT1628 giữ. Tablet build/cài đè1.0.8+15, PID16995 foreground; APK installed SHA256 trùng build `cb1bcf5e737f06ece3dba134211f4312e27fae0bc2faa4db568bf4177fb4eb9c`. Backup APK14 giữ. Blocker reload cũ đã đóng.
- Phát ba câu giọng SYNTHETIC loa Pi→mic production, không inject. S1 STT/provider/nội dung đã clear hỏi lại/fallback, nhưng subtitle FAIL: PUBACK timeout segment6 làm backend báo publish failed/clear caption dù late Pi ACK queued/playing/played. S1 actual7 played/6 completed. Gemini/Codex kiểm exact IDs độc lập.
- S2 giữ full tail “và vì sao”, một WAV23.744s; so ba ngành riêng, khuyên Cơ điện tử có lý do, không correction IUH.7/7 played+completed, full text khớp answer. S3 SQLite đúng X03.01A/NhàX/Lầu3,1/1 played+completed. Hai scenario đạt trong điều kiện synthetic, không human PASS.
- Observer foreground thu ba WAV mic16kHz mono PCM16. RMS3156.918/2915.315/2645.205; clipping0.0405%/0.0411%/0.0527%. Không gán0%, không đổi gain/VAD, không suy người thật từ nguồn tổng hợp1.5. Tổng15 IDs played/14 subtitle completed. Observer end trước S3 played; ACK cuối từ backend/journal/tablet.
- Full backend1336 passed/3 skipped/109 subtests; tooling39 passed; Flutter events33 passed; self-checks/diff check exit0. JSON recent-log slice S2 unknown được full raw audit bổ sung, không đổi JSON gốc. S1 JSON answer trống vì partial marker, không phải DeepSeek im lặng.
- Evidence `artifacts/e2e_la1_live_20261013_1301/REPORT.md`. Claude nhận evidence, lập advisory `.ai-flow/E2E_LA1_LATE_ACK_ADVISORY.md`; chưa code fix late ACK. Backend cuối idle queue0; MQTT active; observer thoát. **CHANGES_REQUIRED**, iteration27; human/face/timer chưa kiểm.

## Face E2E continuation — 13/10/2026 16:24–16:31

### GHIM — kiểm người thật cùng người dùng

- E2E mới13/10/2026 17:55: restart backendfixed PID6596, MQTT giữ; tablet1.0.9+16 APKhash khớp, Audio_service parity. S1/S2/S3 scoped acoustic PASS, S3 repeat ghi riêng:9/7/1/1played+completed,18IDs/caption đủ,4WAV clip0%. S2 ảnh mới exec-out/provenance hiện đúng lời nhắc hồng, không tái hiện chữ cũ. S1/S2/S3repeat timer8.002/8.001/8.002s+face/session12s. S3đầu mất mặt37/144packets nên không PASStimer, repeat145faceTrue đạt. Vision còn thiếu2dòng gesture_session_id so local, chưa deploy; humanvoice/toàn diện/networkfault riêng chưa kiểm. Report `artifacts/e2e_s123_20261013_174615/REPORT.md`; overallCHANGES_REQUIREDiteration32 không thay scopedPASS.

- Repair mới17:43: DeepSeek đã fix hai lỗi thu evidence (fallback nhận ảnh cũ và caller liệt kê old path khi captureFalse). Có provenance .capture.json và regression RED/GREEN. GPT45runner/38Flutter/5audit PASS, analyze sạch; Gemini6capture PASS. Widget thật11segment→8s hiển thị đúng text/pink, không tái hiện app bug nên không sửa app. **S2 live chưa clear**, chờ kịch bản bạn cung cấp để đối chiếu capture mới; không thay human gate bằng tests. Handoff `.ai-flow/DEEPSEEK_S2_CAPTURE_FIX_IMPLEMENTATION.md`, reviewiteration31.

- Chưa kiểm giọng người thật. Người dùng và GPT sẽ cùng kiểm sau kịch bản toàn diện kế tiếp; giữ mục này cho tới khi có bằng chứng và xác nhận hoàn thành. Giọng tổng hợp + mặt người thật không thay gate giọng người thật.
- Người dùng xác nhận packet ngoài kịch bản xuất hiện khi đang mở nhạc và thỉnh thoảng hát. Ghi nhận nguồn âm theo xác nhận người dùng; không quy thành lỗi mic hoặc thêm repair VAD từ packet này.
- Trình tự được yêu cầu: fix S2 nhắc hồng giữ chữ cũ; chờ người dùng giao kịch bản toàn diện; GPT phát sound, người dùng cung cấp mặt; sửa lỗi phát sinh nếu có; sau đó cùng kiểm người thật. Không tự chạy kịch bản toàn diện trước khi nhận kịch bản.

### Kết quả mới nhất: restart + E2E — 13/10/2026 17:26

### Bổ sung mới nhất — hội thoại thích ứng một wake, 13/10/2026 22:23

- “Adam ơi” riêng một lần, tiếp D1–D5 không wake mới, sound AI + camera thật. Adam so sánh/đính chính ranh giới/tư vấn theo mục tiêu; D5 lại chuyển Cơ điện tử được khuyên thành Cơ khí chế tạo dù STT đầy đủ/WAV0clip. Chưa đạt nhớ tham chiếu “ngành bạn vừa khuyên”.
- D6 sửa hiểu nhầm chưa phát: phiên đóng sau45s idle khi detector hụt mặt~0.3s; không đánh thức lần hai để che lỗi. D1 nguồn demo1.5 bị qualityfaultclip12.70% mất đầu, chỉnh riêng nguồn1.0→0.7, không production gain/VAD change.
- 25audioIDs/75ACKs,24IDs dialogue+1clarify input phụ;23/24dialoguecaptioncompleted, finalfollowup fullprogress đủ chữ nhưng thiếu markercompleted. Final log thấy reminder8s, không quy timer/renderbug. Observers900s tựthoát, runtimegiữ chạy. CHANGES_REQUIRED iteration33; chưa apprepair. Report artifacts/dialogue_mechatronics_automation_20261013_2203/REPORT.md. HumanvoiceGHIMkhông thay đổi.

### Báo cáo lịch sử 17:26

Backend cũ19960/launcher25024 đã dừng; bản sửa PID19132 chạy từ17:17:21, MQTT giữ. Tablet1.0.9+16. Muse bỏ. Blocker reload ở mục17:10 bên dưới đã đóng.

S1/S2/S3 giọng SYNTHETIC qua loa→mic thật với camera thật: trả đúng nội dung,6/11/1 IDs played/completed, caption khớp answer; baWAV clip0%. S2 giữ “và vì sao”, STT còn “thi” thay “thích” nhưng không làm sai answer. Timer8.004/8.001/8.002s không còn reset bởi gaze; mặt/session giữ12s sau caption cuối.

**Chưa đạt:** S2 ảnh nhắc hồng vẫn giữ câu trả lời cuối; log activation không chứng minh UI đúng. S1/S3 hiển thị đúng. GPT/Gemini xác nhận mismatch, root cause render chưa rõ; Claude đưa diagnostic plan cho DeepSeek Flutter/tooling, Gemini chỉ backend. Chưa repair mới. Human/multiple-speaker/lateACK-livefault/visionparity/release chưa kiểm. Input4 ngoài trial UnknownValue chưa rõ nguồn.

Targeted backend100PASS/7subtests, tooling5PASS, exact-ID/caption checks PASS. Report/data `artifacts/e2e_face_reload_20261013_1735/REPORT.md`; actual acoustic17:18–17:23, nhãn1735 không phải giờ chạy. **CHANGES_REQUIRED**, repairiteration30. Backend mới/MQTT giữ chạy; observers tự thoát.

### Implementation/verification sau kế hoạch — 13/10/2026 17:10

Geminiđãsửa latePUBACK/PiACK reconciliation/caption vàneutralfollowuptemplates;DeepSeekđãsửatimeridempotent2dòng,toolingpostwait/snapshot/errorprovenance/clockoffset. Muse403FreeTierErrortrướcexecution;DeepSeeknhậntooling,khôngbypass. GPTfullbackend1341PASS/3skipped/109subtests,Flutter37PASS/analyzeclean,tooling39+5PASS;Gemini độc lập37+5PASS.

Tablet1.0.9+16đãbuild/cài-rgiữdata,installedhashkhớpbuild,APKcũbackup. **Backendreloadbịtoolpolicychặntrướcexecution**,PID19960/launcher25024vẫnbảncũ;khôngchạyE2Efixtrêntổhợpmixedversions. UsercầndừngbackendthủcônggiữMQTT5808,rồimớikhởifixedbackendvàthuE2E. Report `artifacts/e2e_face_fixed_20261013/REPORT.md`. **CHANGES_REQUIRED**,iteration29;live/human/multiple-speaker/visionparitychưađóng.

- Đã mở `Computer_vision_1` headless trênPi,camera thật,giọngSYNTHETIC. Ba câu đều trả nội dung,18audioIDs played. S1/S3 đủcompleted;S2cuối thiếumarker nhưng fullprogress+ảnh đủ chữ,không mấtcaption.
- Lỗi mới confirmed: gaze~12Hz reset timer8s. Gemini diagnostic vàGPT rerun FAIL9.04s;existing33testsPASS. LiveS3 giữ mặt/session12s sau subtitle cuối,144faceTrue packets,không audio mới,không nhắc hồng. Chưa fixapplication.
- S1 tự thêm nhận định tâm trạng từ camera qua socialfollowup;không phải cảm xúc người tự khai. Plan sửa tối thiểu cùnglateACK đã biết,không hạguard/chỉnhgain/VAD.
- WAV S1/S2/S3 RMS1988.819/1907.974/1696.001,clip0%;input phụ3.744s STTUnknownValue gâyclarify,chưa rõ nguồnâm. Human/multiple-speaker vẫn chưa kiểm.
- Report `artifacts/e2e_face_live_20261013_1623/REPORT.md`;planClaude đượcGPT đối chiếu `.ai-flow/FACE_E2E_NEXT_PLAN_20261013.md`. **CHANGES_REQUIRED**,iteration27 giữ;vision/backend/MQTT còn hoạt động,observers đã thoát.
