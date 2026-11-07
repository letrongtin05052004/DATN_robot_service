# Kế hoạch E2E tiếp theo — sau sửa backend 14/10/2026

## Trạng thái hiện tại — 15/10/2026 (mục này override các mục 14/10 bên dưới)

Rollout16:13 đã nạp source mới: backend runtime11940/launcher23452, HTTP8008/WS8765, Pi `.121` audio/Vision active, tablet WS đã kết nối; MQTT giữ nguyên. App1.0.13+20 không có sửa Flutter mới, hash APK cài khớp local. Chưa phát sound/E2E. Camera thấy mặt nhưng snapshot ID ambiguous; kiểm ID trước wake khi user sẵn sàng. Báo cáo `../artifacts/rollout_20261015_mixed_ready/REPORT.md`. Mục rollout này thay trạng thái chưa triển khai của bản sửa bên dưới.

Verification cuối bản sửa: backend1559PASS/4skip cũ/111subtestsPASS. Báo cáo [mixed speech](../artifacts/mixed_speech_repair_20261015/REPORT.md), XML `../artifacts/mixed_speech_repair_20261015/pytest_final.xml`. Chưa coi E2E PASS; phần cần vận hành vẫn đúng3 gate bên dưới.

Sửa backend mới chưa triển khai/restart. Replay song ngữ thật tại `../artifacts/mixed_speech_repair_20261015/BILINGUAL_FINAL_PROBE.json`: vi-VN nghe `Blackberry passport`; en-US cùng audio có `Raspberry Pi 4`; câu gửi tiếp giữ nguyên phần Việt và đúng tên Pi4. Recovery chỉ hỗ trợ tên/model Raspberry Pi có bằng chứng duy nhất; tên/model xung đột hoặc thiếu bằng chứng phải hỏi lại, không tự đổi điện thoại thật thành board. Probe không phát loa, không thay thế E2E.

Trace mới ghi ACK receipt/callback và WS queue/lock/send theo `message_id`, kèm wall/monotonic; giữ format collector ACK cũ. Trễ phụ đề 25,879 giây ở lượt lịch sử chưa xác định nguyên nhân, chưa coi đã fix chỉ vì đủ marker. Lượt test tới cần thu log backend/Pi/tablet đồng thời và hiệu chỉnh clock như bài trước.

Provider thật ĐÃ kiểm, không còn hạng mục provider UNTESTED: STT `../artifacts/mixed_speech_repair_20261015/STT_LIVE_PROBE.json`, TTS `../artifacts/mixed_speech_repair_20261015/TTS_FINAL_PROBE.json`. Fault "một span lỗi thì fail cả segment, không partial" đã có unit test pass; không phải việc vật lý mới. Mixed Việt/Anh đã có unit test `AI ADAM/tests/test_mixed_speech_pronunciation.py` (catalog/span split, SSML Azure escape quote, Edge mock) và `AI ADAM/tests/test_mixed_speech_dialogue_matrix.py` (5 cặp ngắn/dài qua repair + routing thật).

**Còn đúng 3 cổng vật lý phải chạy trên robot thật:**

1. Mixed term semantic + nguồn hỏi: câu mixed (Pi/PLC/ngành) phải được hiểu đúng tên và đúng ý đã hỏi. Raw STT không cần exact — chỉ cần repair/LLM ra đúng tên/ý.
2. STT early UI latency: feedback nhận âm thanh/typing phải hiện sớm và không kẹt typing.
3. Subtitle ACK timing: phụ đề khớp `message_id` và đúng thời điểm ACK phát.

**Không phải gate mới:** bộ 5 cặp câu ngắn/dài chỉ là thiết kế của một bài test duy nhất (dialogue matrix), không đẻ hạng mục vật lý riêng. Câu mơ hồ phải hỏi lại — không ép `Redmi` thành Raspberry Pi.

Bảng prompt 5 cặp ngắn/dài dùng đúng trong `test_mixed_speech_dialogue_matrix.py` (kỳ vọng là repair/routing thật; không yêu cầu mock LLM trả lời đủ mọi ý semantic):

| # | Câu ngắn | Câu dài |
| --- | --- | --- |
| 1 | `Raspberry Pi là gì?` | `Em cho anh biết Raspberry Pi là gì và dùng để làm gì trong robot tự hành?` |
| 2 | `cài app cho điện thoại Redmi chạy Android` | `Anh muốn cài app Android trên điện thoại Redmi để điều khiển robot qua Bluetooth` |
| 3 | `Cơ điện tử và Tự động hóa khác nhau thế nào?` | `Theo anh, nên chọn ngành Cơ điện tử hay Tự động hóa cho công việc chế tạo máy?` |
| 4 | `PLC dùng làm gì?` | `Trong dây chuyền tự động hóa, PLC dùng làm gì và nối với thiết bị nào?` |
| 5 | `Cho anh hỏi học phí và học bổng ngành Cơ điện tử?` | `Cho anh hỏi học phí ngành Cơ điện tử bao nhiêu và học bổng xét thế nào?` |

Guard negative Pi: `Redmi robot dùng GPIO điều khiển` (thiếu context điện thoại/Android) phải clarify, không tự đổi thành Raspberry Pi.

Lưu ý `../artifacts/e2e_live_20261015/turn.py`: lượt sửa hiện chỉ probe, không phát. Khi chạy như một acoustic turn, script **sẽ phát ra loa Pi** — không phải "chỉ generate".

## Kết quả vận hành mới nhất — 21:02–21:11, Pi .121

Đã chạy checklist sau xác nhận người dùng, bản sửa đã nạp. Delivery24/24 và reminder5.001s PASS; video29137frames không tái hiện nháy nhanh trong cửa sổ ghi được. **CHANGES_REQUIRED:** giữ tham chiếu ngành qua lượt xen kẽ/trả đủ các phần câu hỏi (M2/M3), tên phần cứng RaspberryPi→Redmi làm đổi hướng trả lời (M5). Chỉ còn xử lý hai nhóm này từ evidence rồi kiểm lại đúng ca; không chạy lại toàn checklist cũ. MCU/robot độc lập đạt caM4, câu dài không mất đầu nhưng chưa đạt đúng phần cứng. Report `../artifacts/e2e_dialogue_live_20261014_121_210144/REPORT.md`. Giọng người thật và độồn tiếp tục để riêng. Nội dung phía dưới là kế hoạch/baseline trước lượt vận hành này.

## Checklist hiện tại — đóng ba nhóm tồn đọng

Cấu hình lượt vận hành kế tiếp theo yêu cầu mới: Pi `192.168.1.121`, gain loa Adam `1.0`, giọng phát `1.0`; mic giữ `1.1`. Các mức `0.5`/`0.7` bên dưới là cấu hình cũ, không áp dụng lượt kế tiếp.

Cập nhật chốt: code + replay ba nhóm đãPASS, backend1435PASS/3skip cũ/111subtestsPASS. Báo cáo `../artifacts/dialogue_closure_20261014/REPORT.md`. **Chỉ còn bước vận hành của bản này:** nạp backend đã kiểm, một wake/một hội thoại khuyên ngành → hỏi ngành/kỹ năng → phản biện MCU theo câu trả lời thật với mặt user. Thu STT/audio/subtitle đồng bộ; chưa gọi E2E mới PASS. Không bắt kiểm lại timer/đổi người đã đạt khi các phần đó không đổi; không mở checklist coding mới. Danh sách ba nhóm dưới đây giữ làm tiêu chí đã kiểm/retest khi rollout.

Kế hoạch sửa `.ai-flow/DIALOGUE_CLOSURE_PLAN.md`, evidence `../artifacts/dialogue_closure_20261014/`. Không chạy lại toàn bộ checklist cũ mỗi lần sửa.

1. Ngữ cảnh: đã chốt Cơ điện tử → hỏi “ngành vừa khuyên” đúng ngành; chưa chốt/phiên mới phải hỏi lại. Câu robot/PLC đầy đủ không bị ghép câu cũ; câu rút gọn thật vẫn hiểu.
2. Nội dung: hỏi kỹ năng mới không bị phủ định tư vấn thừa; MCU riêng không bị nói bắt buộc mọi robot. Kiểm LLM thật, không lấy fake response làm bằng chứng nội dung.
3. STT: replay WAV M4 giữ phản biện đầu và câu hỏi cuối; hỏng một đoạn không gửi câu thiếu. Unit tests + dịch vụ STT thật; acoustic E2E phân biệt riêng khi người dùng sẵn sàng.

Đã có bằng chứng riêng, không mở sửa lại: marker20/20, reminder5.001s, đổi người45.050s. Video180s đã audit đủ10.714frames, không đảo pink→cyan trong hai khoảng hồng quan sát; chỉ PASS cửa sổ đó. Flutter191/1 thiếu raw là ghi chú lịch sử chưa tái hiện, không khẳng định đã sửa và không đẻ thêm hạng mục coding không có nguyên nhân. Phần dưới giữ làm checklist nền/lịch sử.

Trạng thái: planning; chưa triển khai hoặc chạy E2E theo checklist này.

Cập nhật sau vận hành14/10: đã chạy một phần checklist trên bản mới; kết quả hiện hành tại `../artifacts/e2e_operational_20261014_live/REPORT.md`. T3 FAIL và một lỗi rewrite mới chưa sửa; bước người khác đứng thay chưa kiểm. Dòng planning trên là baseline trước chạy, không phải trạng thái hiện hành.

## Phạm vi

Xác nhận bản sửa trên robot bằng giọng tổng hợp phát qua loa vào mic thật, quan sát tablet và camera thật. Pi dự kiến `192.168.1.231`; phải kiểm lại kết nối trước khi chạy.

Không đánh giá khả năng nghe theo độ ồn, không triển khai khử ồn. Nội dung đó tách sang `test_ồn_rms.md`, lập kế hoạch sau. Giọng người thật tiếp tục để sau. Không đổi gain Adam 0.5, nguồn phát 0.7, VAD, ngưỡng nhận diện, guard hoặc source policy; không restart MQTT, không cập nhật OS/dependency.

## Phân công

- GPT điều phối, ghi bằng chứng và tự kiểm kết quả.
- Gemini chính backend, phải xác nhận kết nối công cụ thực tế và cùng review/test; không ghi nhận đã kiểm khi công cụ trả aborted.
- DeepSeek hỗ trợ backend/coding theo phương án GPT nếu phát sinh lỗi tái hiện được. Chỉ một coding agent ghi workspace tại một thời điểm.
- GPT thay Claude (hết quota), lập phương án sửa từ bằng chứng. Gemini giữ backend chính; GPT xử lý logic Vision nếu cần và đã chốt phạm vi. Không gọi Claude hoặc Muse.
- Người dùng hỗ trợ mặt chủ phiên, mặt người khác và rời camera khi được yêu cầu. Không tự coi đã hoàn thành các bước này.

## Chuẩn bị và nạp bản sửa

1. Kiểm tra kết nối Pi/tablet, trạng thái backend, MQTT, audio và Vision; ghi PID, thời điểm khởi động, version/hash và cấu hình đang dùng.
2. Khi backend không còn lượt đang phát/xử lý, dừng đúng backend cũ rồi khởi động bản sửa. Nếu backend đã tắt thì chỉ khởi động mới. Giữ MQTT và các tiến trình không cần thay.
3. Xác nhận PID mới, source/hash bản sửa, trạng thái idle và kết nối tablet. Không lấy PID mới đơn thuần làm bằng chứng đã nạp đúng code; không tự build/cài APK nếu không có thay đổi cần triển khai.
4. Bật thu log backend, STT raw/alternatives/confidence/repair reason, câu hỏi đã resolve, câu trả lời, session/owner, sự kiện audio và phụ đề theo message_id. Thu ảnh/video tablet có timestamp và nguồn capture mới; ghi rõ nguồn giọng SYNTHETIC.
5. Chỉ phát câu tiếp sau khi lượt trước phát xong và hệ thống sẵn sàng. Nếu đóng phiên, ghi rõ rồi mới mở phiên khác; không lén gọi wakeword lại để che lỗi.

## Checklist 6 mục

### T1 — Đúng bản đang chạy

- Mục đích: tránh test bản cũ hoặc tổ hợp component không rõ version.
- PASS: có bằng chứng bản sửa đã nạp, backend/tablet kết nối, không kẹt thinking/speaking trước test.

### T2 — Phân biệt cơ điện tử và cân điện tử

- Phát: “Robot cho tôi biết ngành cơ điện tử học những gì?”
- Phát đối chứng thiết bị: “Bạn cho tôi biết cách chọn cân điện tử 5 kg?” và “Cân điện tử dùng trong dây chuyền PLC hoạt động thế nào?”
- Thử câu thiếu ngữ cảnh: “Bạn nói rõ hơn về cơ điện tử được không?”; đối chiếu điều Adam thực sự nghe, không tự gán là mơ hồ chỉ vì kịch bản muốn vậy.
- PASS: câu ngành học không bị chuyển sang thiết bị; câu thiết bị không bị ép thành ngành. Khi các cách đọc thực sự xung đột và không đủ căn cứ, Adam hỏi lại.
- Nếu STT không sinh cặp alternatives cân/cơ: chỉ ghi đạt các câu đã quan sát; nhánh xung đột thực tế là chưa tái hiện, không suy PASS từ unit test.

### T3 — Tham chiếu ngành vừa khuyên

- Bắt đầu “Adam ơi” một lần cho cuộc hội thoại chính; các câu tiếp dùng Robot/Adam/bạn, không gọi wakeword lại khi phiên còn hoạt động.
- Hỏi so sánh cơ điện tử và tự động hóa; nêu mục tiêu học/làm rồi yêu cầu khuyên một ngành. Đọc câu trả lời thật trước khi chọn câu tiếp.
- Khi Adam đã khuyên rõ: hỏi “Ngành bạn vừa khuyên cần học lập trình và PLC đến mức nào?” rồi truy vấn tiếp theo nội dung Adam trả lời.
- Thử riêng tình huống chỉ so sánh, chưa khuyên hoặc không có lịch sử trong phiên mới; không giả định câu so sánh chắc chắn không chứa khuyến nghị.
- PASS: bám đúng khuyến nghị gần nhất dù ngành khác được nhắc sau; nếu không có khuyến nghị rõ thì hỏi lại, không tự chọn ngành.

### T4 — Marker hoàn tất phụ đề

- Thu thứ tự sự kiện full text, subtitle progress/completed, speaking/mouth và ACK audio cho từng message_id xuyên suốt T2/T3; có cả câu trả lời dài và nhiều segment.
- PASS cho lượt mới: nội dung và âm thanh đầy đủ, các segment/terminal event khớp contract, không treo phụ đề.
- Nếu thiếu marker: giữ raw log và ảnh/video, phân loại thiếu log, thiếu event hay lỗi UI trước khi đề xuất sửa. Không suy mất chữ/âm thanh chỉ từ thiếu marker.
- Lượt mới đạt không chứng minh nguyên nhân lỗi marker lịch sử đã được sửa.

### T5 — Tablet, dòng hồng và lỗi Flutter lịch sử

- Quan sát xuyên suốt nghe, thinking, speaking và quay lại lời nhắc; ghi lại cả lần chuyển trạng thái ngắn, không chỉ ảnh cuối.
- PASS cho lượt mới: lời nhắc hồng đúng nội dung, không nháy về câu trả lời cũ khi đang nhắc/nghe, không kẹt thinking sau nhiều lần clarify.
- Khi lỗi xuất hiện: ghim thời điểm, session/message_id, log và video để tái hiện; không đổi completion semantics khi chưa có nguyên nhân.
- Lỗi Flutter lịch sử thiếu tên test/assertion vẫn là unknown nếu chưa tái hiện hoặc không bổ sung được bằng chứng; không gộp thành đã sửa.

### T6 — Regression timer và đúng chủ phiên

1. Sau âm thanh cuối, kiểm lời nhắc hồng tự xuất hiện sau 5 giây, không cần chủ phiên trong camera. Ghi mốc audio kết thúc và mốc nhắc; đối chiếu nguồn timer thực tế, báo riêng độ trễ quan sát nếu có.
2. Yêu cầu người dùng rời hẳn camera; xác nhận thời điểm chủ phiên vắng. Quay lại trước 45 giây để kiểm việc nhận lại đúng chủ và reset thời gian vắng.
3. Lặp lại với chủ phiên ngoài hẳn camera, người khác đứng thay. Người dùng xác nhận không lọt mặt chủ vào khung hình; giữ đủ thời gian để kiểm đóng phiên.
4. PASS: không đóng trước 45 giây liên tục vắng đúng chủ; người khác không reset timer. Đối chiếu mốc Vision xác nhận vắng và mốc đóng với chu kỳ xử lý thực tế; báo thời gian đo được, không chấp nhận một khoảng mất mặt ngắn để đóng phiên.
5. Nếu không có người hỗ trợ hoặc không xác nhận được mặt chủ ngoài khung hình: ghi chưa kiểm/không kết luận, không dùng injected ID thay E2E thật.

## Thứ tự và kết luận

Chạy T1, rồi T2–T5 với giọng phát; T6 cần phối hợp người dùng. Nếu lỗi làm hỏng điều kiện test, dừng phần phụ thuộc để giữ bằng chứng, không tiếp tục rồi báo PASS.

Mỗi mục ghi: bản chạy, câu phát/câu STT thực tế, đáp án Adam, timestamp, session/message_id, đường dẫn evidence và kết quả PASS/FAIL/chưa kiểm/chưa tái hiện. Không dùng kết quả unit test thay bằng chứng E2E.

Nếu FAIL: GPT tóm tắt evidence và đề xuất sửa nhỏ nhất thay Claude; Gemini chính backend, DeepSeek coding hỗ trợ theo ownership tuần tự; GPT + Gemini review và kiểm lại ca lỗi cùng regression liên quan. Ghi cả lần FAIL ban đầu, không ghi đè log.

Điều kiện kết thúc lượt: báo riêng đạt, chưa đạt và chưa làm. Chỉ chốt các gate có bằng chứng; giữ hai lỗi lịch sử chưa rõ nguyên nhân nếu chưa điều tra được. Baseline local trước rollout xem `../artifacts/repair_backend_20261014/REPORT.md`.
