# repair60 — Gemini phản biện59, GPT tự đối chiếu

Gemini `.ai-flow/GEMINI_RESUME59_REVIEW.md` CHANGES_REQUIRED. Regex `nao.*co(hoc|day).*khong de` đang bypass formalcourse và trượt synonym. Phải xoá heuristic này, không vá bằng thaynao|gi đơn thuần. Minimal grammar phân biệt choice-of-programming-languages for research vs actual course/enrollment/institution. Không Titan/Pythoncasealiases, không arbitraryresearchword bypass.

Requiredtrue (ngành/khoa officialcourse), không có tài liệu vẫn honestguard:
- Ngành cơ điện tử có môn nào có dạy PLC không để sinh viên đăng ký?
- Khoa cơ điện tử có học phần nào có dạy Python không để em học?
- Khoa cơ điện tử có học phần nào có dạy Python không để nghiên cứu AI?
- Chương trình đào tạo có ngôn ngữ lập trình nào có học Python không để nghiên cứu AI?
- IUH có ngôn ngữ lập trình nào có học Python không để nghiên cứu AI?
- Cơ điện tử có học SCADA không để phục vụ đồ án?

Requiredfalse publicexploratory choice/question, preserve providerclarificationandpending flow:
- Mình muốn hỏi cơ điện tử sẽ học những ngôn ngữ lập trình nào có học TiTan không để nghiên cứu về mảng AI
- Mình muốn hỏi cơ điện tử sẽ học những ngôn ngữ lập trình gì có học TiTan không để nghiên cứu về mảng AI
- Mình muốn hỏi cơ điện tử sẽ học những ngôn ngữ lập trình gì có học SCADA không để nghiên cứu về mảng robot
- Em tư vấn giúp anh về ngành Cơ điện tử được không? Tóm lại mình nên bắt đầu học phần nào?

Formalcourse/evidence explicitmarkers must outrank exploratory exception. Generic hocphan nào personalpart vs `Khoa ... có học phần nào có dạy...` course distinction. Use boundedstudy-category/interrogative + purpose grammar for publicprogramming researchchoice if needed, not term names or arbitrarynao anywhere. No need elaborate newabstraction, classifier-only small diff. `src` sourceguards unchanged. Newtest append balancedcases; preserve all legacytests. Each oldfailed q mustactuallystream and preservepending existingtests cover. Mainindependentfullsuite beforeE2E.
