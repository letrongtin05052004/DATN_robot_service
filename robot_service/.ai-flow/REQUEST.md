# REQUEST — E2E Pi/tablet 192.168.1.231

## Tiếp tục tự động 19/10/2026

User tái xác nhận full access trong phạm vi task và vòng tự test → tìm lỗi → phản biện giữa Codex/Gemini/DeepSeek → plan → sửa → test logic → test thực tế; chỉ complete khi đủ acceptance G01–G12. Không thay quyền thành bỏ guard/chính sách công cụ hoặc ép PASS. Foreground observer/physical driver chạy được; giữ gain0.65/mic1.1/VAD/timer/IPA/MQTT và raw evidence.

## Khôi phục Python — quyền mới nhất 18/10/2026

User yêu cầu cài lại tất cả môi trường Python liên quan dự án rồi tiếp tục task. Cho phép tạo lại venv/cài dependency trong phạm vi dự án, giữ bản cũ để đối chiếu. Không đổi OS/Python hệ thống Pi/MQTT; khóa dependency mới vì lock backend cũ không còn. Full regression backend OFF trước reload và physical0.65 hai phía. Xem `.ai-flow/ENV_RESTORE_20261018.md`.

## Điều phối ba bên và nghiệm thu toàn checklist — 18/10/2026

Quyền mới nhất: Codex lập kế hoạch/điều phối/kiểm chứng; Gemini phụ trách phương án backend và cùng Codex kiểm thử; DeepSeek là coding owner. Cả ba phản biện khi có lỗi, sửa và kiểm lại gồm loa–mic thực tế cho tới khi các mục chưa đạt/chưa làm đều được nghiệm thu. Không tự dừng tại một batch PASS, không đánh dấu complete khi checklist còn mở. Giữ giới hạn dự án, một coding agent mỗi lượt, không hạ acceptance để qua test. Tiếp tục giữ hai gain0.65, mic1.1, auto noise thích nghi; không sửa VAD/timer/IPA khi chưa có bằng chứng và kế hoạch riêng. Pi192.168.1.175, MQTT giữ hoạt động. Full access trong phạm vi task, không mở rộng Git/OS/dependency hoặc bịa dữ liệu test.

## Âm lượng hai phía 0.65 — quyền mới nhất 18/10

User yêu cầu tiếp tục, cả Adam và nguồn hỏi0.65. Thay mọi gain0.6/0.8 cũ: SPEAKER_VOLUME_BOOST0.65, peerINPUT_VOLUME0.65 áp một lần từoriginalgain1. Mic1.1, auto detectnoise luôn mặcđịnh, VAD/timer/IPA giữ. User báooffnhưng GPTxácminhbackend23524/20208 vàAudioactive; đãdừng có kiểmtraidentity để nạp cấu hình. GiữMQTT. Sau validation GPTdeployconfigPi+restartAudio/backendsource76newlog; không đổiappFlutter. E2E chưaPASS.

## Yêu cầu auto detect độ ồn 18/10

User yêu cầu luôn auto detect độ ồn môi trường. Dùng cơ chế AdaptiveVADTracker hiện có và đang bật mặc định: calibrate lúc mởmic, feed_idle_chunk liên tục mỗi khung nền khi mic nghe; freeze nền khi đã xác định phrase và mute khi Adam phát để tránh học giọng thành nền. Không hiểu 'luôn' là học cả speech/playback. GPT xác minh hash Pi/local giống nhau, livefloor/threshold thay đổi, test_adaptive_vad59PASS/6subtests. Chưa cần code/cấu hình mới để bật tínhnăng đãhoạtđộng. Không bật SoX hay đổi VAD constants khi chưa có evidence riêng. Không tuyên bố VAD xác định nguồnngười/TV hoặc triệt mọi loại ồn. Gain peer0.8/Adam0.6/mic1.1 giữ.

## Điều chỉnh âm lượng nguồn hỏi 18/10 — quyền mới nhất

User yêu cầu tăng giọng phát cho Adam nghe lên0.8. Chỉ peer/source playbackgain0.8 một lần từ sourceoriginalgain1; giọng Adam vẫn0.6, mic1.1, VAD/timer/IPA khôngđổi. Quyền này thay mọi yêu cầu peer0.6 cũ; không áp0.8 lên file đã giảmâm0.6. Driverphysical_pair.py thuộc GPT testtooling, không sourceappchange/không cần buildbackend. Lượtstandard76_session0.6 đãdừng để đổi mức, khôngPASS; E2E mới dùngoutdirfresh.

## Điều chỉnh nguồn test 18/10 — thuật ngữ phải đọc chuẩn

User phản hồi mẫu bio-c/bi eo cờ không nghe hiểu; từ đây không phát mẫu cố tình méo thuật ngữ này trong test thực tế. Dùng câu hỏi hợp lệ với PLC, SCADA, Python, AI, AIoT, IoT đọc chuẩn tiếng Anh theo shared IPA; không tự tạo lỗi đọc để ép thử memory. Nếu STT thật nghe sai từ nguồn chuẩn, giữ raw và kiểm đính chính tự nhiên cùng phiên. Mẫu méo/negative có thể giữ làm logic regression nhưng không đại diện chất lượng phát âm hay input người dùng chuẩn. Gain hai phía0.6 giữ nguyên.

## Quyền mới 17/10 — user xác nhận “cho phép”

Riêng phiên không có owner được bind khi bắt đầu: hết phiên sau 45 giây không tương tác thực sự; không tính lúc Adam xử lý hoặc phát giọng. Không gia hạn bởi mặt lạ, gói Vision hay ACK cũ. Giữ quy tắc vắng đúng owner của phiên có mặt, timer nhắc 5 giây, gain Adam/giọng hỏi 0.6, mic 1.1 và VAD. Quyền này thay giới hạn cấm đổi điều kiện timer ở các mục cũ; không thay các ràng buộc khác.

## Tiếp tục 17/10/2026 — quyền hiện hành

Pi `192.168.1.175`; user yêu cầu âm lượng phát Adam và giọng hỏi đều `0.6` (mỗi đường chỉ áp gain một lần; không đổi MIC_GAIN/VAD/giọng IPA). GPT điều phối và kiểm chứng; DeepSeek tham gia coding/review, Gemini review phản biện tuần tự. Tiếp tục repair56, không coi video là toàn bộ phạm vi: bổ sung ca cơ điện tử cơ bản/trung cấp/nâng cao và ca phủ định, ngữ cảnh, reset. Logic PASS không thay E2E loa–mic thật; chỉ nạp bản đã kiểm, giữ MQTT. Không giả face/query/ACK; giữ safety/source/privacy và timer hiện hành. Không cam kết độ chính xác tuyệt đối ngoài dữ liệu đã kiểm.

## Hiện hành 17/10/2026 — video test 16.10, GPT + Gemini 3.8

Amendment mới nhất: user cho phép E2E không cần mặt Vision để mở hội thoại. Dùng wake/touch hợp lệ (`REQUIRE_FACE_FOR_WAKEUP=False` đã có), không giả dữ liệu face/identity. Timer owner-absence45s vẫn giữ; ghi rõ giới hạn phiên không có owner, không coi phiên reset do timeout là test memory cùng phiên.

Video local `test 16.10.mp4` (420.033s). Sửa mất ngữ cảnh khi đính chính bio-c → PLC trong cùng phiên (21:17:53–21:18:42), Python → bài Thịnh và AI → ai (21:20:21 trở đi). Giữ nguyên văn toàn bộ lượt user/assistant tới hết phiên, thực sự dùng lịch sử để hiểu câu nối tiếp; reset khi hết phiên. Chuẩn hóa thuật ngữ theo bằng chứng/ngữ cảnh, không biến đại từ ai hoặc tên người thành thuật ngữ bừa bãi. Giữ giọng phát âm Adam hiện tại.

User chỉ định GPT + Gemini 3.8: GPT planning/điều phối/verification/E2E; Gemini sửa backend và review chéo. Chỉ định này thay phân công DeepSeek/Antigravity mặc định trong lượt này. Không hai coding agent cùng ghi. Kiểm tra kết nối trước. Cho phép phát giọng loa–mic thật, thu data, lặp repair/review/test và nạp bản cuối; giữ MQTT. Không inject query/face/ACK để giả E2E. Chỉ `complete` khi các ca thực tế đạt; source PASS không thay E2E. Không bảo đảm độ chính xác STT/LLM với mọi giọng chưa kiểm thử.

Hợp đồng: `.ai-flow/SESSION_CONTEXT_20261017_PLAN.md`; evidence `artifacts/session_context_20261017/`.

## Hiện hành — voice/sync round2

Hợp đồng yêu cầu `artifacts/voice_sync_round2/REQUEST.md`, videoDrive1ZlVvyj8WEMdEON5yDF5_AUeTM3K-S9wo. User yêu cầu review/plan/fix/test rồi stop runtime robot trừMQTT và nạp version mới tự động. Phụ đề tiến theo tiếng và miệng thay fullcaption; nghe cách đọc thuật ngữ Việt,giữ phát âmAdam,chuẩn hóa displayAI/Python/AIoT/IoT/SCADA/PLC; voice-only không đề nghị gõ. Quyền này thay giới hạn no-rollout của task cũ. Không đổi sourceguard/gain/VAD/timer/OS,không fine-tune dịch vụ ngoài.

## Rollout15/10 sau video fix — đã được user cho phép

User yêu cầu “tiến hành stop all tiến trình trừ mqtt, cập nhật và nạp các version mới nhất”. Thực hiện trong phạm vi runtime robot: stop backend/Audio/Vision/tablet, giữ MQTTWindows/Pi; build/cài đè tablet1.0.14+21 giữdata, restart backend source mới và Audio/Vision. Bằng chứng/readiness `artifacts/rollout_video_20261015/REPORT.md`. Quyền mới thay giới hạn chưarollout bên dưới cho lượt nạp này; không tự mở hội thoại/phát sound hoặc nângOS/dependency.

## Quyền tiếp tục15/10/2026

Sau blocker Antigravity headless `command`, người dùng xác nhận “TÔI CẤP FULL ACCESS CHO B”. Cho phép tiếp tục track C tự động qua orchestrator `-Unattended` trong ownership đã duyệt, rồi Codex verification. Không đổi quyền/cấu hình lâu dài; không mở rộng sang deploy/restart/build/cài APK/phát loa hoặc backend mới.

## Amendment 15/10/2026 — video người dùng IMG_4823.MOV (hiện hành)

Xem video Drive `1xcgGE2EaPdB91H_OLawmpdUgu1TusBIl`, tổng hợp bốn lỗi user nêu và lỗi quan sát thêm có timestamp, lập plan và fix. Một giọng Adam đọc English terms đúng, không đổi âm sắc; mặc định vai trò Khoa Công nghệ Cơ khí IUH, không hỏi thừa trường hoặc từ chối đính chính IUH; phụ đề theo kịp audio; câu trả lời gọn đủ ý. Không bịa dữ liệu chương trình IUH chưa nguồn. Request/evidence mới: `artifacts/user_video_review_20261015/REQUEST.md`. Gemini backend lead, DeepSeek coding tuần tự guarded; Codex plan/review/verification, không Claude/Muse; không tự deploy/restart/phát sound trong lượt sửa.

## Amendment15/10 sau E2E provider — bốn yêu cầu mới

Chuẩn hóa phát âm tiếng Anh của tên sản phẩm/thuật ngữ cơ điện tử trong câu tiếng Việt, thống nhất nguồn hỏi và giọng Adam nhưng giữ nguyên display text. Giảm thời gian STT/hiện câu hỏi, có phản hồi nhận âm thanh sớm không giả transcript. Xử lý phụ đề kẹt dù loa phát đủ và false route Redmi→phòngX03.12 từ chính dữ liệu test. Thêm regression cân bằng50%hỏi ngắn nối tiếp/50%hỏi nhiều ý; không ép mọi người hỏi ngắn. Codex lênplan/review mỗibatch; Gemini backendchính, DeepSeek coding tuần tự; Codex+Gemini kiểm lại. Không tựplayback/restart trong lượt sửa; gate E2E cùnguser sau logicverification. Không đổiVision/timer/gain/VAD hoặc scope tiếngồn. Context .ai-flow/MIXED_SPEECH_CONTEXT.md.

## Amendment 15/10/2026 — sửa provider sau test thật

User yêu cầu nêu nguyên nhân và fix DeepSeek timeout, Qwen dở câu và Edge TTS403. GPT plan/verification; Gemini chính backend, DeepSeek hỗ trợ coding tuần tự; không Claude/Muse/Flutter. Chỉ sửa provider/config/completion handling và dependency Edge khi đã có probe chứng minh. Không phát loa hoặc chạy tiếp E2E; giữ Azure hoạt động, MQTT/Vision/timer/gain. Không đổi khóa coding thành khóa runtime, không tự sửa cấu hình chung 9Router hoặc dữ liệu gateway. Hợp đồng `.ai-flow/PROVIDER_REPAIR_PLAN.md`.

## Amendment mới nhất — ba lỗi E2E .121, 14/10 tối

User yêu cầu GPT đọc/lập plan; Gemini chính backend, DeepSeek coding; GPT+Gemini review/test logic. Sửa mất tham chiếu ngành/trả thiếu các ý, tên sản phẩm/thuật ngữ cơ điện tử (RaspberryPi→Redmi), và trường hợp có tiếng nhưng phụ đề không chạy. Context `.ai-flow/POST_LIVE_REPAIR_CONTEXT.md`. Không tự deploy/restart/phát sound; báo sau logic verification để cùng user test. Giữ gain1.0/1.0, mic1.1, timer5s/45s, Vision/MQTT/VAD/guard; không Claude/Muse. Amendment này thay giới hạn không-đổi-ACK/Flutter cũ chỉ trong phạm vi phụ đề có bằng chứng.

## Amendment mới nhất — chốt tồn đọng hội thoại/STT

User yêu cầu tiếp tục fix mục chưa đạt và ba việc đầu chưa làm; giảm việc, không mở scope mới. GPT thay Claude; Gemini chính backend; DeepSeek hỗ trợ coding tuần tự. Contract `.ai-flow/DIALOGUE_CLOSURE_PLAN.md`: khuyến nghị ngành/ngữ cảnh, nội dung MCU, nguyên nhân STT mất đầu câu và kiểm lại. Không sửa Flutter/Vision/timer/gain/VAD, không mở test tiếng ồn/giọng người thật. Quyền sửa này thay giới hạn chỉ-marker của amendment cũ bên dưới.

## Amendment mới nhất — historical marker/Flutter, GPT thay Claude

User loại Claude vì hết quota. GPT phụ trách context, phương án và verification; Gemini chính backend/event; DeepSeek hỗ trợ test/coding tuần tự. Scope lượt này: marker completed lịch sử và lỗi Flutter lịch sử thiếu assertion. Tái hiện trước, sửa tối thiểu khi có bằng chứng; không gọi Claude/Muse, không restart/deploy/phát sound. Không sửa hai lỗi hội thoại còn mở, Vision, gain hoặc timer 5s/45s. STT sai chữ nhưng hiểu đúng nghĩa không tự coi FAIL. Kế hoạch: `.ai-flow/HISTORICAL_MARKER_PLAN.md`.

## Cập nhật phạm vi — kiểm thử tiếng ồn tách riêng, 14/10/2026

Kế hoạch test tiếp theo đã cập nhật tại `docs/test_E2E_tiep_theo.md`: T1 đúng bản, T2 STT cân/cơ, T3 tham chiếu ngành, T4 marker phụ đề, T5 tablet/dòng hồng, T6 regression5s/45s đúng chủ. Đây là cập nhật kế hoạch; chưa thực hiện restart hoặc E2E. Regression5s/45s trong lượt này thay giới hạn không mở lại gate cũ bên dưới, không tự thay logic/ngưỡng.

Yêu cầu Adam nghe được người hỏi trong môi trường ồn được ghim tại `docs/test_ồn_rms.md`, lập kế hoạch sau. Loại đánh giá khả năng nghe theo độ ồn khỏi context công việc và tiêu chí nghiệm thu E2E hiện tại; không yêu cầu triển khai khử ồn. Kiểm tra bản sửa STT cân/cơ vẫn giữ trong phạm vi hiện tại, không dùng để kết luận khả năng nghe trong tiếng ồn.

## Amendment14/10 — annotation1 repair backend

GPT review/tóm tắt → Claude kế hoạch cụ thể → Gemini chính backend, DeepSeek hỗ trợ backend và coding → GPT+Gemini review/test. Cho phép DeepSeek coding backend theo batch được giao, thay giới hạn ownership cũ. Coding tuần tự; không Muse. Context `.ai-flow/REPAIR_20261014_CONTEXT.md`; không sửa gate5s/45s đã đạt, giữ gain/VAD/guard/sourcepolicy, giọng người thật để sau. Không tự deploy/restart chỉ từ request review/coding này; validation local trước.

## User amendment mới nhất — reminder5s, 14/10/2026

Sau Adam phát xong audio cuối,5s tự hiện lời nhắc hồng trong phiên cònactive, không cần mặt/chủ phiên hiện diện. Thay yêu cầu8s vàowner-display-gate cũ; giữbackend45s/identity/session/audio cancellation. Contract `.ai-flow/REMINDER_5S_PLAN.md`; deployment/validation `artifacts/face_session_live_20261014/reminder_5s/REPORT.md`.

## Contract amendment — triển khai Face E2E, 13/10/2026 (ưu tiên cao nhất)

- User yêu cầu triển khai kế hoạch Claude, fix rồi test E2E thực tế; báo cáo đạt/chưa đạt/chưa làm.
- Gemini sở hữu backend; DeepSeek sở hữu Flutter timer; Muse sở hữu tooling kiểm E2E. GPT điều phối/giám sát, cùng Gemini verification. Phân công này thay no-DeepSeek và agent mặc định cũ. Coding tuần tự Gemini → DeepSeek → Muse.
- Cho phép reload backend đã sửa, build/cài đè APK giữ data, chạy giọng SYNTHETIC qua loa/mic production với mặt thật nếu hiện diện. Không dừng MQTT, không tự đồng bộ vision khác hash, không đổi gain/VAD/guard/sources.

## Repair mới 11/10/2026 — mic/STT thật
- Người dùng cho phép tiếp tục sửa khi phát hiện lỗi. Giữ loa Adam gain 70%.
- Sau reboot Pi, mic raw channel 0 từng bằng 0 rồi tự có tín hiệu; channel 1 chủ yếu là nhiễu. Không remap sang channel 1 chỉ vì một mẫu âm.
- Phát gTTS qua loa Pi ở 70%: backend nhận WAV nhưng STT `UnknownValue`, tablet không có subtitle mới. Raw channel 0 thu đồng thời, giới hạn spike và khuếch đại offline cho STT `em nên chọn cơ điện tử hay tự động hóa`. Cần xử lý tín hiệu yếu và startup câm theo cách bounded, không biến nhiễu thành câu hỏi.
- DeepSeek backend sở hữu Audio_service/voice listener; Antigravity chỉ sở hữu Flutter nếu có lỗi tablet độc lập. Codex điều phối, test thực tế và kết luận.

- Người dùng yêu cầu vận hành thật trên Pi `192.168.1.231` và tablet USB: build/cài Flutter mới, khởi backend, chạy Pi loa→mic→STT→LLM→TTS→ACK và xác minh subtitle tablet.
- Codex điều phối, DeepSeek backend scout/repair, Gemini Flutter scout/repair, Codex/Gemini subagents đọc độc lập. Coding agents không chạy đồng thời. Model theo độ khó; 9router `cx/gpt-6-sol` cho Codex advisory.
- Tạo prompt mới ngoài kịch bản cố định, kiểm timer hồng 8 giây trong phiên khi có người và không nói; vàng cam ngoài phiên. Chỉ tính PASS nếu có evidence trực tiếp; injected event phải tách riêng.
- Nếu không thể xác nhận mặt/người, ghi unknown thay vì gọi PASS. Đếm answer, subtitle, audio message IDs và session từng lượt.
- Màu vàng cam `#FFA500` giữ nguyên cho Adam chờ phục vụ ngoài phiên.
- Sau khi Adam phát xong câu trả lời cuối trong phiên còn active, bắt đầu timer 8 giây.
- Nếu sau 8 giây user vẫn hiện diện nhưng chưa có câu nói mới, đổi phụ đề sang hồng neon `#FF007F`, nội dung báo Adam vẫn đang lắng nghe trong phiên hiện tại.
- Hủy timer khi có speech/subtitle/mouth mới, user biến mất, `conversation_active=false`, disconnect hoặc dispose. Không gọi idle reset khi chuyển hồng.
- Giữ mọi thay đổi khác. Chỉ logic tests; không báo PASS E2E.
- Sau STT phải có bước chuẩn hóa bounded dựa trên ngữ cảnh phiên và vai trò Adam; không sửa bừa transcript, không bịa dữ kiện, và giữ raw STT để audit. Lỗi phát âm gần nghĩa như CAD/két phải được hỏi lại hoặc chuẩn hóa có bằng chứng ngữ cảnh trước khi scope guard.

## Repair mới — Gemini backend, Pi 192.168.1.121
- Người dùng xác nhận mic đặt sát loa; không quy lỗi cho vị trí mic nếu chưa chứng minh.
- Gemini/Antigravity sở hữu backend repair thay DeepSeek; tuyệt đối không gọi DeepSeek nữa. Subagent độc lập review code sau sửa.
- Bắt buộc test vận hành thật loa Pi→mic Pi→MQTT→STT→LLM→TTS→Pi ACK/tablet; không sửa README.md; lặp cho tới kết quả đáng tin, không bị giới hạn max_iterations cũ.

## Contract amendment — explicit acoustic loopback test
- Cho phép Gemini thêm test mode explicit chỉ dùng trên Pi để đo loa→mic→MQTT→STT→LLM→TTS→tablet. Test mode phải opt-in bằng environment/service override, mặc định production không đổi.
- Test mode phải ghi rõ mode trong journal/log, giữ raw WAV, không tự động hạ guard production, không nhận noise ngoài mode, và phải tháo sau verification.
- Evidence bắt buộc: raw capture metrics, STT alternatives/confidence, normalized query, answer, audio message IDs/ACK played, tablet subtitle/session evidence.

## Contract amendment — manual mic sample, 2026-10-12
- Người dùng đã tự kiểm `python3 test_mic_record.py` trên Pi: `boosted_mic` 16 kHz mono PCM16, file `test_record.wav` nghe rõ và không nhiễu nền.
- Cho phép dùng đường tín hiệu/format tốt hơn format raw stereo cũ để hiệu chuẩn Adam; backend do Gemini 3.8 Flash High sửa.
- Tiêu chí audio dựa trên đường production `boosted_mic` có evidence sạch, không bắt kênh stereo không được dùng phải sạch. Không coi raw channel 1 là bằng chứng độc lập của lỗi mic production; cũng không coi unit test là PASS E2E.

## Contract amendment — E2E LA1, 2026-10-13 (ưu tiên cao nhất)

- Request mới nhất repair phiên/owner/reminder: `.ai-flow/FACE_SESSION_CONTEXT.md`. Timeout 45 giây liên tục từ lúc không thấy đúng mặt người giữ phiên, không phải mặt bất kỳ hoặc hoạt động hội thoại cuối. GPT Vision, Claude kế hoạch, Gemini backend, DeepSeek tablet, không Muse; coding tuần tự. GPT+Gemini chỉ kiểm logic, chưa deploy/restart/E2E; đợi user cung cấp mặt lượt sau. Phạm vi sửa chỉ timeout/owner gating và reminder flicker; context drift/missing completed vẫn tồn đọng riêng.

- Request mới nhất: một hội thoại thích ứng so sánh Cơ điện tử/Tự động hóa, AI phát sound/user cung cấp mặt. Bắt đầu riêng “Adam ơi” đúng một lần; sau đó Robot/Adam/bạn, không wake mới, hỏi tiếp dựa answer vừa nhận. Cho kiểm acoustic thật, không chạy kịch bản khác hay sửa ứng dụng trong lượt verification. Kết quả artifacts/dialogue_mechatronics_automation_20261013_2203/REPORT.md; D6 chưa phát vì phiên đóng, không đánh thức lại.

- Annotation1 request tiếp theo: bật các thành phần Adam đang off và kiểm gesture thật ngay. Cho phép khởi backend/mở tablet/reconnect bằng preset ADB Reverse và restart riêng Vision để kiểm session đổi/sequence thấp, giữ MQTT/audio đang active. Không đồng nghĩa human voice/toàn diện PASS. Evidence artifacts/gesture_live_20261013_2145/REPORT.md.

- Request mới nhất: “vậy hãy fix lại cho đồng bộ đi” cho phép backup/deploy riêng Vision Pi với local và khởi/kiểm Vision. Xác minh cả emotion_detection.py và gesture_detector.py, không chỉ 2 dòng payload. Không restart MQTT/audio/backend, không OS/dependency update. Evidence artifacts/vision_sync_20261013_2137/REPORT.md; human voice/toàn diện vẫn deferred.

- Request mới nhất sau repair31: cho phép đóng backend hiện tại/khởi bản hiện tại mới, kiểm phiên bản phần mềm và chạy acoustic thực tế S1/S2/S3 ngay. Quyền này thay giới hạn chờ kịch bản đối với riêng S1/S2/S3; kịch bản toàn diện và human voice vẫn chờ user. Giữ MQTT, không cập nhật OS/dependencies/vision mù; kiểm runtime/source/APK parity, capture provenance mới và review GPT/Gemini.

- Request tiếp theo supersedes giới hạn report-only: cho phép chẩn đoán và sửa S2 hồng giữ câu trả lời cuối, thêm regression và verification. Ghim gate giọng người thật để user+GPT cùng kiểm sau. Packet ngoài trial được user giải thích do mở nhạc/hát, không coi lỗi mic. Sau fix chờ user giao kịch bản toàn diện, GPT phát sound/user cung cấp mặt; không chạy trước. Backend vẫn Gemini, Flutter/tooling DeepSeek, Claude phương án, GPT/Gemini kiểm; không Muse.

- Request mới nhất: stop backend cũ, khởi bản sửa rồi test E2E thực tế, liệt kê đạt/chưa đạt/chưa làm; bỏ Muse. Rollout thành công và dữ liệu mới tại `artifacts/e2e_face_reload_20261013_1735/REPORT.md`. Không tự mở rộng sang repair ứng dụng mới trong lượt báo cáo.

- 13:01 request: đóng tiến trình Adam cũ trừ MQTT, nạp bản mới nhất và thu E2E thật. Cho phép Stop-Process backend/launcher đã xác minh, restart riêng audio-service, build/cài đè tablet 1.0.8+15 giữ data, acoustic ba scenario và observer WAV bounded. MQTT không dừng; guard và thông số production giữ nguyên. Lượt thu này chưa sửa lỗi backend mới phát hiện; evidence và advisory đã bàn giao. Data mới `artifacts/e2e_la1_live_20261013_1301/REPORT.md`.

- Request mới: dựa data lập lại kế hoạch và fix; kiểm DeepSeek vì sao câu đúng phạm vi không trả lời. Cho phép Gemini sửa backend/tests, diagnostic provider thật và acoustic sau reload; không hạ guard/duyệt nguồn.

- 12:10: người dùng yêu cầu phát giọng trò chuyện với Adam để lấy data thực tế, xác nhận backend đã dừng. Cho phép khởi động backend mới rồi acoustic SYNTHETIC loa Pi→mic→STT→LLM→TTS→ACK/tablet S1/S2/S3; không thay gate người nói thật, không bơm query/transcript để tính acoustic.

- Bổ sung quyền live rollout: người dùng xác nhận “sẵn sàng full quyền cho b”. Cho phép backup/cập nhật riêng capture cap Pi 15→30, restart audio-service và backend đã sửa, kiểm live S1/S2/S3. Không thay acceptance người thật bằng synthetic; không đổi các thông số khác.

- Tiếp tục `docs/test_E2E_la1.md`: S1 fallback guard do khẳng định IUH thiếu nguồn; S2 mất đuôi “và vì sao”; S3 giữ regression.
- Phân công mới thay mọi phân công/no-DeepSeek cũ: GPT tổng hợp context; Claude kiến trúc/phương án; Gemini toàn bộ backend kể cả Audio_service/tests; DeepSeek coding ngoài backend theo ownership; Codex và Gemini verification, trả vấn đề chưa đóng lại Claude.
- Dùng subagents hỗ trợ. Coding agents tuần tự. Không đổi guard/duyệt nguồn PENDING_REVIEW, gain/mic/ALSA/MQTT/VAD 180 RMS, không sửa README. Không báo PASS người thật từ tests/acoustic.
- Request chi tiết và brief: `E2E_LA1_REQUEST.md`, `E2E_LA1_CONTEXT.md`. Giữ production hiện tại nếu implementer chưa có tool hoặc chưa đủ validation.
