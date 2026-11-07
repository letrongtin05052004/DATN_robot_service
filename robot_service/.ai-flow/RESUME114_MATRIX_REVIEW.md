CHANGES_REQUIRED

Nguồn: `physical114_matrix065/result.json`, `capture114_matrix065/summary.json`, `live114_matrix_1750/backend.stdout.log` trong artifacts/session_context_20261018. Hai câu hỏi TTS chuẩn, original gain1 áp0.65 một lần, Adam0.65, cùng session_20261018_175047_ee9bfb10. Không inject transcript/ACK.

- M2 PID: raw `điều khiển tốc độ động cơ bản thì ID tăng hệ số tích phân quá lớn có rủi ro gì nói ngắn`. Trả lời vọt lố/dao động/bão hòa tích phân hợp lý cho ca này. Nhận PID FAIL; không toàn gate PASS.
- H3: raw `Robot hai khớp quay sản có thể có nhiều niềm động học nghiệp không Nêu điều kiện nói ngắn`, alternative có động học nghịch. Provider deepseek/cloud_first nêu `bình phương khoảng cách nhỏ hơn hoặc bằng tổng bình phương hai chiều dài khớp` và `hàm arccos cho hai giá trị góc mỗi khớp`. Factual FAIL, guard accepted_domain_knowledge không chứng minh đúng kiến thức.
- Oracle 2R phẳng: giả thiết chiều dài dương, khớp không giới hạn, chỉ vị trí; |l1-l2|<=r<=l1+l2; q2=±acos((r²-l1²-l2²)/(2l1l2)), q1 phụ thuộc q2. Biên hai nhánh trùng; l1=l2,r=0 là trường hợp suy biến riêng, không luôn đúng một nghiệm.

Gemini xác nhận lỗi công thức/nhánh; đề xuất prompt đặc thù hình học chưa được Codex chấp thuận vì nguy cơ chỉ vá case. Yêu cầu lại phương án chung + heldouts. Chưa sửa factual track, không claim complete. Native115 độc lập là prerequisite ASR, không xử lý lỗi kiến thức này.
