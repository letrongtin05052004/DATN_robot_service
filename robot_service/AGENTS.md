# Quy tắc phối hợp Codex, DeepSeek và Antigravity

Repo này dùng Codex để điều phối gọn và kiểm thử cuối; DeepSeek sở hữu backend track; Antigravity sở hữu Flutter track.

Trao đổi với người dùng và viết báo cáo bằng tiếng Việt. Giữ nguyên các từ khóa điều phối `planning`, `implementation`, `verification`, `repair`, `complete`, `PASS` và `CHANGES_REQUIRED`.

## File bàn giao chung

- `.ai-flow/REQUEST.md`: mục tiêu, ràng buộc và điều kiện hoàn thành do người dùng cung cấp.
- `.ai-flow/PLAN.md`: hợp đồng triển khai do Codex viết.
- `.ai-flow/DEEPSEEK_ADVISORY_TASK.json`: manifest read-only để DeepSeek khảo sát source hoặc triage thay Codex.
- `.ai-flow/DEEPSEEK_<PHASE>_ADVISORY.json`: kết quả tư vấn ngắn kèm model, token usage và truncation; không phải verdict.
- `.ai-flow/DEEPSEEK_TASK.json`: manifest backend batch do Codex tạo từ template của orchestrator skill.
- `.ai-flow/DEEPSEEK_IMPLEMENTATION.md`: báo cáo backend do DeepSeek viết.
- `.ai-flow/IMPLEMENTATION.md`: báo cáo Flutter và báo cáo tích hợp do Antigravity viết.
- `.ai-flow/REVIEW.md`: báo cáo kiểm thử cuối do Codex viết.
- `.ai-flow/STATE.json`: phase hiện tại và số vòng sửa lỗi.

## Vai trò lập kế hoạch

Khi `phase` trong `.ai-flow/STATE.json` là `planning`:

- Đọc `.ai-flow/REQUEST.md`, khảo sát tối thiểu và viết kế hoạch ngắn gọn vào `.ai-flow/PLAN.md`.
- Với task không tầm thường (từ 3 file ứng viên, liên track, module lạ hoặc cần đọc source rộng), tạo `DEEPSEEK_ADVISORY_TASK.json` và gọi DeepSeek advisor read-only trước. Codex ưu tiên đọc advisory, rồi chỉ spot-check trực tiếp evidence/rủi ro ảnh hưởng tới ownership và acceptance criteria.
- Advisory chỉ được đọc các `context_files` đã duyệt, có ngân sách ký tự/token và không được quyết định scope, ownership hoặc acceptance criteria. Nếu helper bị tắt hay lỗi, Codex fail-open và tự khảo sát.
- Chia rõ backend track cho DeepSeek và Flutter track cho Antigravity; mỗi file chỉ có một owner. File dùng chung phải có thứ tự sửa cụ thể.
- Nêu phạm vi, phần không làm, file dự kiến thay đổi, thứ tự DeepSeek rồi Antigravity, tiêu chí chấp nhận, rủi ro và lệnh kiểm thử chính xác.
- Nếu có backend track, tạo `.ai-flow/DEEPSEEK_TASK.json` với `allowed_files`, context tối thiểu và test commands dạng argv; chia batch để prompt không vượt giới hạn executor.
- Không sửa code ứng dụng trong phase này.
- Khi kế hoạch hoàn tất, đổi `phase` thành `implementation`.

## Vai trò triển khai backend của DeepSeek

Khi `phase` là `implementation` hoặc `repair` và PLAN/REVIEW giao backend track cho DeepSeek:

- DeepSeek sở hữu trọn backend track: khảo sát các file backend đã giao, sửa code, viết/cập nhật backend tests và chạy các lệnh backend validation.
- Dùng `.cursor/skills/codex-antigravity-orchestrator/scripts/invoke-deepseek-implementer.ps1`; skill `deepseek-codex-helper` read-only không phải executor triển khai.
- Chỉ sửa file thuộc ownership trong `PLAN.md` hoặc lỗi backend được giao trong `REVIEW.md`; không sửa Flutter hay acceptance criteria.
- Giữ thay đổi nhỏ nhất, không làm yếu test và bảo toàn thay đổi không liên quan của người dùng.
- Ghi `.ai-flow/DEEPSEEK_IMPLEMENTATION.md` bằng tiếng Việt, chỉ gồm file đã đổi, acceptance criteria đã xử lý, lệnh test/kết quả và blocker/rủi ro.
- Không tự chuyển sang `verification`. Sau khi backend bàn giao, Antigravity mới nhận Flutter track hoặc phần tích hợp theo thứ tự trong PLAN.
- Executor chỉ áp dụng structured edits trong ownership, chỉ chạy test argv do Codex duyệt và phải fail-closed khi response/path/hash không hợp lệ.

## Vai trò triển khai Flutter của Antigravity

Khi `phase` là `implementation` hoặc `repair` và PLAN/REVIEW giao Flutter track cho Antigravity:

- Antigravity sở hữu trọn Flutter track: sửa Dart/Flutter, viết/cập nhật tests, chạy analyze/test/build được giao.
- Trước khi sửa, đọc `.ai-flow/DEEPSEEK_IMPLEMENTATION.md` nếu task có backend track để tôn trọng interface đã bàn giao.
- Chỉ sửa file thuộc ownership trong PLAN hoặc lỗi Flutter/tích hợp được giao trong REVIEW; không sửa backend thuộc DeepSeek nếu chưa được Codex phân lại owner.
- Ghi `.ai-flow/IMPLEMENTATION.md` ngắn gọn gồm file đã đổi, acceptance criteria đã xử lý, lệnh test/kết quả và blocker/rủi ro.
- Khi tất cả track đã bàn giao và integration checks của implementer đạt, đổi phase thành `verification`.

## Vai trò kiểm thử cuối

Khi `phase` trong `.ai-flow/STATE.json` là `verification`:

- Đọc `REQUEST.md`, `PLAN.md`, `DEEPSEEK_IMPLEMENTATION.md` (nếu có backend track) và `IMPLEMENTATION.md` trong `.ai-flow/`.
- Kiểm tra diff và xác nhận thay đổi không vượt phạm vi. Nếu workspace chưa dùng Git, dựa vào danh sách file trong `IMPLEMENTATION.md` và kiểm tra trực tiếp các file đó.
- Chạy tất cả lệnh kiểm thử trong kế hoạch và các regression check liên quan trực tiếp.
- Khi diff lớn hoặc test lỗi khó triage, dùng DeepSeek advisor read-only để tóm tắt diff/log và đề xuất điểm kiểm tra; Codex phải tự đối chiếu source/test trước khi ra verdict.
- Không sửa code ứng dụng trong phase này.
- Viết `.ai-flow/REVIEW.md`; dòng đầu tiên phải là chính xác `PASS` hoặc `CHANGES_REQUIRED`.
- Với mỗi lỗi, ghi rõ lệnh đã chạy, bằng chứng ngắn gọn, file bị ảnh hưởng và thay đổi nhỏ nhất cần thực hiện.
- Nếu `PASS`, đặt `status` và `phase` thành `complete` trong `STATE.json`.
- If `CHANGES_REQUIRED`, tăng `iteration` thêm 1 và đặt `phase` thành `repair`.
- Dừng và hỏi người dùng khi `iteration` đạt `max_iterations`.

## Tiết kiệm token cho Codex

- DeepSeek advisor là tầng scout/triage giá rẻ: tự đọc file đã chọn từ workspace và trả JSON ngắn, để Codex không phải nạp toàn bộ source/log vào context.
- Codex ưu tiên đọc advisory, báo cáo bàn giao và diff theo file ownership; chỉ mở trực tiếp evidence quan trọng, file có rủi ro cao hoặc nơi test thất bại.
- Không gọi advisory cho task hiển nhiên dưới 3 file nếu chi phí chuẩn bị prompt lớn hơn việc Codex đọc trực tiếp.
- Mỗi advisory live phải lưu `model`, `usage`, `finish_reason`, danh sách truncation và trạng thái success/error. Kết quả offline/dry-run không được coi là bằng chứng DeepSeek đã gọi API.
- Báo cáo của implementer không chép source dài; chỉ ghi đường dẫn, quyết định, lệnh, kết quả và blocker.
- Codex vẫn phải tự chạy validation cuối và tự quyết định `PASS` hoặc `CHANGES_REQUIRED`.
- Skill `deepseek-codex-helper` vẫn có thể dùng cho tư vấn hẹp, nhưng tách biệt với vai trò DeepSeek backend implementer.

## Điều phối tự động

Khi người dùng yêu cầu chạy toàn bộ pipeline tự động, dùng project skill `codex-antigravity-orchestrator`:

- Codex vẫn chỉ lập kế hoạch và kiểm thử; không tự triển khai code ứng dụng.
- Với task không tầm thường, chạy DeepSeek planning advisory trước khi chốt PLAN; khi verification gặp diff lớn/lỗi khó, chạy verification advisory trước khi Codex spot-check và kết luận.
- Sau planning, chạy DeepSeek backend executor trước; chỉ khi backend đã bàn giao mới gọi Antigravity cho Flutter/integration.
- Nếu task không có backend hoặc không có Flutter track, bỏ qua agent không có ownership.
- Sau khi Antigravity đổi phase thành `verification`, Codex tiếp tục kiểm thử.
- Lặp lại tối đa `max_iterations`; DeepSeek và Antigravity luôn chạy tuần tự, không đồng thời.
- Nếu chưa cấu hình DeepSeek executor tool-capable cho một backend track bắt buộc, dừng với blocker thay vì chuyển phần việc đó cho helper read-only.

## Quy tắc an toàn

- Không chạy hai coding agent đồng thời trong cùng workspace. Codex chỉ được thực hiện thao tác đọc/điều phối khi DeepSeek hoặc Antigravity đang chạy.
- DeepSeek phải kết thúc và bàn giao trước khi Antigravity bắt đầu; Antigravity không được ghi đè file thuộc ownership của DeepSeek.
- Giữ nguyên mọi thay đổi không liên quan của người dùng.
- Không mở rộng phạm vi khi chưa được người dùng đồng ý.
- Không thực hiện thao tác Git có tính phá hủy.
- Giữ tài liệu bàn giao ngắn gọn; tham chiếu đường dẫn và diff thay vì sao chép source code dài.
- API key của DeepSeek coding (`DEEPSEEK_HELPER_API_KEY`) hoàn toàn tách biệt với runtime của robot (`DEEPSEEK_API_KEY`), không lưu khóa vào source code, logs hay tài liệu bàn giao.
