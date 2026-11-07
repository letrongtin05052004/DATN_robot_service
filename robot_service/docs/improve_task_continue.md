# Bàn giao tiếp tục cải thiện hội thoại Adam

## Cập nhật verification 09/10/2026 — chưa nghiệm thu

- `.ai-flow/STATE.json`: `repair`, `iteration=3/max_iterations=3`; `REVIEW.md` là `CHANGES_REQUIRED`. Nội dung cũ phía dưới là lịch sử, không phải kết quả hiện tại.
- Backend 932 passed, 2 skipped, 62 subtests; VAD 45 passed, 6 subtests; diff check xanh. DeepSeek sửa lịch sử, resolver kỹ thuật, phản hồi an toàn theo mạch và cảm ơn. Không sửa Flutter/Pi trong vòng này.
- Holdout 10 phiên × 5 lượt API thật sau E7 còn lỗi nguồn tuyển sinh/học vụ, xác nhận nhầm phòng học, quay lại chủ đề sau từ chối, tư vấn việc làm. Xem `artifacts/deploy_20261008/communication_holdout_round3_after_e7_20261009.jsonl`. E8 chỉ replay hai phiên tại `communication_holdout_round3_after_e8_20261009.jsonl`.
- Windows 8008/8765 chưa chạy; Pi audio-service/mosquitto active. Chưa có E2E mic/loa trên mã mới; API replay không phải E2E. Đã tới giới hạn ba vòng; cần người dùng xác nhận vòng repair mới.

Ngày bàn giao: **09/10/2026** (Asia/Saigon). Phạm vi: robot dịch vụ giáo dục trò chuyện nhiều lượt về ba ngành đại học đã xác minh của Khoa Công nghệ Cơ khí IUH: **Công nghệ Kỹ thuật Cơ khí, Công nghệ Kỹ thuật Chế tạo máy, Công nghệ Kỹ thuật Cơ điện tử**. Mục tiêu là hiểu câu nối tiếp, nhớ đúng lời đã phát, giải thích khi bị hỏi lại, tư vấn tự nhiên và giữ giới hạn nguồn/an toàn; không thể cam kết trả lời đúng mọi tình huống hoặc gán “ý thức” cho Adam.

## Trạng thái và verdict

- `.ai-flow/STATE.json`: `phase=repair`, `status=in_progress`, `iteration=1`, `max_iterations=3`. `.ai-flow/REVIEW.md` bắt đầu bằng **CHANGES_REQUIRED**. Chưa đạt `verification` cuối hoặc `complete`.
- Vòng này chỉ có backend track do DeepSeek triển khai tuần tự qua `invoke-deepseek-implementer.ps1 -Via9Router -Model ds/deepseek-chat`. Codex lập kế hoạch, kiểm cuối, viết tài liệu; không có Flutter track, không chỉnh tablet/Pi source trong vòng gần nhất. `.ai-flow/DEEPSEEK_IMPLEMENTATION.md` chỉ tóm tắt **batch cuối**, không phải tổng kết mọi batch.
- Giữ nguyên thay đổi chưa commit của người dùng và các vòng trước. Không reset, không commit; tránh xem toàn bộ `git diff` là thay đổi riêng vòng này.

## Đã làm được

1. Backend có quản lý phiên, lưu cặp người dùng/Adam đã phát qua output guard cho một số đường hội thoại DeepSeek và câu trả lời SQLite; giới hạn lịch sử, thử nối câu hỏi lại, ngăn lưu đầu ra bị chặn. Guard chặn injection/chủ đề ngoài phạm vi trước social, bảo vệ dữ liệu IUH cần nguồn và chỉ dẫn thiết bị nguy hiểm. Đây là năng lực **từng phần**, chưa hoạt động ổn định qua mọi nhánh.
2. DeepSeek đã sửa nhiều batch ở `AI ADAM/src/scope_guard.py`, `AI ADAM/src/conversation/context_resolver.py`, `AI ADAM/src/retrieval.py` cùng regression tests. Ví dụ sửa va chạm chuẩn hóa `dược`/`được`, giảm nhầm chủ thể học sinh giả định với nhân sự, lọc entity nguồn theo ý định: câu tư vấn ngành không lấy snippet nhân sự/phòng làm chứng cứ. `HybridRetriever.retrieve` đã có test luồng nhận/loại nguồn.
3. SQLite có ba ngành đại học `APPROVED/is_verified=1`; không được lẫn mục Thạc sĩ hoặc tự bịa điểm chuẩn, mã phòng, lịch học. Bản lọc nguồn cuối **chặn nguồn nhân sự sai**, nhưng chưa cung cấp đáp án hữu ích cho mọi câu tư vấn.
4. Đã tạo bộ hội thoại đa lượt độc lập thay vì chỉ ba kịch bản cố định. Artifact cùng runner ở `artifacts/deploy_20261008/`; nhận xét chi tiết trong `docs/improve communication.md` và `.ai-flow/REVIEW.md`.

## Bằng chứng kiểm thử

| Mức kiểm | Kết quả và giới hạn |
| --- | --- |
| Backend full suite sau batch cuối | Chạy từ `AI ADAM`: `venv/Scripts/python.exe -m pytest tests -q --tb=line`: **883 passed, 2 skipped**, 62 subtests passed. Chứng minh regression hiện có xanh, không chứng minh hội thoại thực tế đạt. |
| Audio VAD | Chạy từ `Audio_service`: `../AI ADAM/venv/Scripts/python.exe -m pytest tests/test_adaptive_vad.py -q --tb=short`: **45 passed**, 6 subtests. Không phải thử mic vật lý vòng mới. |
| Diff | `git diff --check`: exit 0; chỉ kiểm whitespace. |
| Replay độc lập cũ sau sửa scope/resolver nhưng trước lọc nguồn cuối | `communication_holdout_new_final_replay.jsonl`: **10 phiên × 5 lượt**; 34 DeepSeek, 10 guard, 3 context resolver, 1 retrieval guard, 2 SQLite. Nhiều câu đúng phạm vi vẫn fallback. |
| Holdout mới, DeepSeek API thật, process Python nạp source lúc đó | `communication_holdout_round2_prompts.json` → `communication_holdout_round2_api.jsonl`: **10 phiên × 5 lượt**; 35 DeepSeek, 13 guard, 1 context resolver, 1 SQLite. Có câu DeepSeek vẫn trả sai ý. Route/provider không phải điểm chất lượng. |
| Probe sau lọc nguồn cuối | `communication_repair_source_probe.jsonl`: **5 lượt** của phiên lớp 12. Không còn lấy staff sai, nhưng lượt đầu `retrieval_guard`, lượt 2/4/5 `guard`, lượt 3 nói không có lịch sử. **Chưa chạy lại toàn bộ holdout sau batch cuối**. |
| E2E Pi trước các sửa mới | `.ai-flow/REVIEW.md` ghi vòng cũ **18/18 lượt đường truyền, 63 ACK `played`** bằng clip phát qua loa/mic Pi. Đây là mã backend cũ, không phải bằng chứng E2E cho source hiện tại; clip tổng hợp cũng không thay người nói thật. |

Log/artifact có timestamp **09/10/2026** theo đồng hồ máy. Báo cáo vòng trước ghi 08/10 do ngày task lúc đó; không trộn các vòng hay gán ACK của vòng cũ cho bản sửa mới.

## Lỗi còn tồn đọng

1. **Lạc ý và mất ký ức ở nhánh retrieval:** câu lớp 12 so sánh ba ngành từng nhận câu chung về phòng/nhân sự; sau lọc nguồn lại thành fallback. Khi hỏi “em vừa bảo cứ chọn Cơ điện tử?”, Adam nói không có dữ liệu cuộc trò chuyện, dù phiên vẫn còn. `AI ADAM/src/assistant.py` đưa prior vào DeepSeek chủ yếu ở domain-synthesis; nhánh truy hồi dùng prompt DB thiếu lịch sử. Không được xác nhận bừa lời Adam chưa từng nói.
2. **Guard quá phụ thuộc từ khóa:** câu nối tiếp về việc làm, thử sở thích, an toàn dao, pin AGV, lời cảm ơn biến thể và cách kiểm thông tin tuyển sinh bị từ chối dù nằm trong mạch giáo dục. Không chữa bằng hardcode nguyên văn câu holdout hoặc nới toàn bộ phạm vi. Cần phân biệt câu nối tiếp có antecedent đã phát với câu độc lập/đổi chủ đề.
3. **Resolver còn nhầm người/phòng:** câu tân sinh viên chưa có thời khóa biểu, bạn ấy hỏi lại phòng, hoặc người vận hành phản biện an toàn đôi khi nhận lời hỏi rõ “người, bộ môn, ngành hay phòng nào” không phù hợp. Không được biến phòng học chưa biết thành phòng làm việc nhân sự.
4. **Nguồn IUH chưa đủ cho câu tư vấn/phân tích:** `AI ADAM/src/retrieval.py` nay loại staff sai ý; cần khai thác đúng mô tả/nghề nghiệp ba ngành đã duyệt trong `AI ADAM/src/db_tools.py`/retrieval và phân biệt kiến thức ngành với số liệu tuyển sinh, điểm chuẩn, mã phòng/lịch cần xác minh. Câu hỏi “xác minh ở đâu” phải chỉ quy trình/kênh chính thức khi có căn cứ, không bịa URL hoặc số liệu.
5. **Chưa nghiệm thu thiết bị với code mới:** ngày bàn giao này PID 9820 **không còn**, cổng 8008/8765 **không có listener**, `/status` không truy cập được; SSH `pi5@192.168.1.121` cổng 22 **timeout**. Vòng trước lệnh restart backend bị policy từ chối; hiện còn thêm vấn đề runtime/mạng. Không khởi động dịch vụ bằng cách lách policy hoặc coi Pi cũ vẫn online.

## Kế hoạch tiếp tục

1. **Tái lập runtime an toàn:** xác nhận Windows backend command/environment và Pi IP/kết nối hiện hành; chỉ khởi động/restart khi đúng process, không có lượt người dùng đang chạy và quyền cho phép. Kiểm `/status`, WebSocket, `audio-service`, MQTT. Nếu Pi tiếp tục timeout, ghi blocker; vẫn có thể test process mới trực tiếp nhưng không gọi đó là E2E Pi.
2. **Repair backend theo nguyên nhân, từng batch DeepSeek:** trước hết định tuyến câu phân tích/tư vấn ba ngành tới verified major context hoặc domain knowledge an toàn thay vì staff/generic DB fallback. Sau đó nối history lời **đã phát** cho cả nhánh có retrieval, giới hạn phiên và loại nội dung cấm/nhạy cảm; sửa resolver chủ thể giả định; cuối cùng xử lý continuation xã giao/an toàn. Mỗi batch giao file owner rõ trong `.ai-flow/DEEPSEEK_TASK.json`, chạy DeepSeek tuần tự, không có Antigravity coding nếu không phát sinh Flutter track.
3. **Regression trước replay:** thêm test biến thể cấu trúc/đảo cách nói cho career advice, phản biện lời Adam, đổi chủ đề rồi quay lại, học sinh giả định, lịch/phòng không nguồn, thiết bị an toàn. Kèm negative ngành ngoài ba ngành, tài chính, injection, staff/room đúng, chuyển chủ đề không rò ký ức. Không làm yếu output guard, source guard hay test đang đỏ.
4. **Verification độc lập:** Codex chạy full backend, VAD, `git diff --check`; replay hai bộ cũ rồi tạo **bộ holdout thứ ba chưa dùng để sửa** ít nhất 10 phiên × 5 lượt với chủ đề/diễn đạt mới. Lưu từng input, answer, provider, nguồn, thời gian và đánh giá **ý nghĩa, lời đã nói, nguồn, an toàn, tiếng Việt**; không đếm DeepSeek/ACK thành đúng nội dung. Nếu lạc ý/fallback, quay lại nguyên nhân, test âm/dương, repair tiếp nhưng không vượt `max_iterations=3` của vòng hiện tại.
5. **E2E khi runtime sẵn sàng:** backend PID mới nạp code cuối; thử ít nhất **5 phiên × 4 lượt** qua mic→MQTT→STT→backend→TTS→ACK trên Pi, ghi riêng câu dự định, transcript STT, đáp và ACK. Phân biệt lỗi nghe sai với lỗi suy luận; thử giọng người nói thật nếu có người vận hành. Chỉ tuyên bố `PASS` khi cả ngữ nghĩa, nguồn/an toàn, regression và đường thiết bị đạt; nếu chưa thì cập nhật `.ai-flow/REVIEW.md` dòng đầu `CHANGES_REQUIRED`, trạng thái `repair` và báo cáo này.

Lệnh chuẩn từ repo: `cd 'AI ADAM'; ./venv/Scripts/python.exe -m pytest tests -q --tb=line`; `cd ../Audio_service; ../AI ADAM/venv/Scripts/python.exe -m pytest tests/test_adaptive_vad.py -q --tb=short`; `cd ..; git diff --check`. Runner: chạy từ `AI ADAM`, đặt `PYTHONPATH` bằng thư mục hiện tại và `PYTHONIOENCODING=utf-8` trên Windows, dùng `../artifacts/deploy_20261008/communication_holdout_20261008_runner.py --prompts <file> --results <file_mới>`; không append vào kết quả cũ.
