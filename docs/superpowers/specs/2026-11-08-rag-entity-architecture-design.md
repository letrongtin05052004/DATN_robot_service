# Đặc Tả Thiết Kế Kiến Trúc: Unified Entity & Relation Resolver + Chuẩn Hóa RAG/FTS5 (Approach B)

- **Ngày:** 2026-11-08
- **Tác giả:** Argon (Gemini 4) & Claude (Official)
- **Phạm vi:** `robot_service/AI ADAM/src/` (`entity_resolver.py`, `database_schema.py`, `init_database.py`, `db_tools.py`, `retrieval.py`, `navigation/room_registry.py`, `navigation/intent_router.py`, `conversation/entity_memory.py`) & `robot_service/AI ADAM/data/khoa_co_khi.db`

---

## 1. Bối cảnh & Mục tiêu

Hệ thống trợ lý giọng nói & dẫn đường **AI ADAM** của Khoa Cơ khí (IUH) gặp lỗi nghiêm trọng ở tầng truy xuất dữ liệu (RAG + SQLite + Định tuyến dẫn đường):
1. **Ví dụ 1 (Truy vấn người phụ trách & Near-Entity):** Khi người dùng hỏi *"ai phụ trách phòng bộ môn cơ điện tử?"*, trong cơ sở dữ liệu không có phòng nào tên chính xác là *"Phòng Bộ môn Cơ điện tử"*, chỉ có **`X03.06 - Phòng Trưởng bộ môn Cơ điện tử`** (do **TS. Lê Ngọc Trân** phụ trách). Tuy nhiên hệ thống lại trả lời về **`X03.07 - PTN. Nhà Máy Thông Minh`** và trả lời vị trí thay vì người phụ trách.
2. **Ví dụ 2 (Dẫn đường & Truy vấn phòng viết dính số `CNC2`):** Trong `voice_listener.log` (`30578–30599`), khi người dùng nói *"Bạn hãy dẫn mình đến phòng CNC2 đi"* hoặc *"Bạn hãy dẫn mình đến phòng thực hành CNC2 đi"*, hệ thống không tách được `"CNC2"` thành `"cnc 2"`, trượt `RoomRegistry`, rò rỉ câu lệnh dẫn đường sang `QA_CHAT`, làm rơi chữ số `"2"` ở bộ tách từ RAG và tự động chèn từ khóa mở rộng `"địa điểm phòng nộp"`, dẫn tới câu trả lời sai hoàn toàn sang **`X02.02 - Phòng Bộ môn Cơ sở Thiết kế Máy`** (nơi nộp khóa luận tốt nghiệp).

### Mục tiêu kiến trúc (Đã được User phê duyệt)
1. **Triển khai Phương án B (`Unified Entity & Relation Resolver` + Chuẩn hóa FTS5 + `Relational FactAssembler`):** Gom toàn bộ việc chuẩn hóa câu hỏi, nhận diện thực thể và suy luận quan hệ về một tầng tất định duy nhất (`< 1 ms` trong bộ nhớ).
2. **Đồng bộ Nguồn Chân Lý Duy Nhất (Single Source of Truth) giữa SQLite và Bản đồ Robot (`iuh_x03_waypoints.yaml`):**
   - **`X03.06`** là **Phòng Trưởng bộ môn Cơ điện tử / Văn phòng Bộ môn Cơ điện tử**, do **TS. Lê Ngọc Trân** (Trưởng bộ môn Cơ điện tử) phụ trách.
   - **`X03.10`** chỉ là **PTN. Đo Lường** (gỡ bỏ phần tên & alias `"Văn phòng Bộ môn Cơ điện tử"` / `"bo mon co dien tu"` bị gán nhầm vào `X03.10`).

---

## 2. Phân tích 6 Nhóm Nguyên Nhân Gốc Rễ (Root Causes)

1. **RC1 — Lỗi chữ `đ/Đ` làm mù SQLite FTS5/BM25 (`database_schema.py:459` vs `retrieval.py:366`):**
   - `knowledge_fts` dùng `tokenize='unicode61 remove_diacritics 2'` trên chuỗi có dấu, giữ nguyên chữ `đ` (`"điện" -> "đien"`), trong khi `_query_terms()` chuyển `đ -> d` (`"dien"`). Hệ quả: Truy vấn `"dien"` trượt 100% bảng `nhan_su`, 100% `nganh_dao_tao` và ~90% `web_document_chunk`.
2. **RC2 — Trộn mô tả tự do (`chuc_nang`) vào khớp thực thể & thiếu Stopwords (`db_tools.py:118–146`):**
   - `tra_cuu_phong_ban` gộp `ma_phong`, `ten_tieng_viet`, `chuc_nang`, `aliases`, `nguoi_phu_trach` thành một `norm_blob` không trọng số.
   - Từ để hỏi **`"ai"`** khớp vào từ viết tắt **`"AI"`** (Trí tuệ nhân tạo) trong `chuc_nang` của `X03.07` (`+5đ`), cộng với `nguoi_phu_trach = "Bộ môn Cơ điện tử"` (`+60đ`) = `65đ`, vượt qua `X03.06` (`60đ`).
   - Đại từ **`"mình"`** (*"dẫn mình đến..."*) bỏ dấu thành `"minh"` khớp vào **`"thông minh"`** của `X03.07` và `X03.03`.
3. **RC3 — Ô nhiễm dữ liệu `X03.10` vs `X03.06` & thiếu JOIN quan hệ `phong_ban` ⇄ `bo_mon` ⇄ `nhan_su` (`init_database.py:163–211`):**
   - `X03.10` bị gán nhầm alias `"bo mon co dien tu"`.
   - `phong_ban` chỉ lưu chuỗi `nguoi_phu_trach = "Trưởng bộ môn Cơ điện tử"` mà không JOIN sang `nhan_su` (`TS. Lê Ngọc Trân`, `phong_ban_id=8`, `bo_mon_id=3`) hoặc `PGS.TS. Đặng Hoàng Minh` (`phong_ban_id=15`, `X02.02`), `PGS.TS. Nguyễn Khoa Triều` (`phong_ban_id=10`, `X03.08`).
4. **RC4 — Lỗi tách chữ-số `CNC2`, mất token số đơn lẻ, mở rộng truy vấn sai & rò lệnh dẫn đường (`room_registry.py`, `intent_router.py`, `retrieval.py`):**
   - `fold_tokens("CNC2")` giữ nguyên `"cnc2"`, không khớp alias `"pth cnc 2"` / `"phong cnc 2"`.
   - `intent_router.py:488`: Khi `room_match.status == "NONE"` nhưng `has_guide_verb == True` (*"Bạn hãy dẫn mình đến..."*), router lại trả về `QA_CHAT` thay vì `CLARIFY_ROOM`.
   - `retrieval.py:367`: `_query_terms` lọc `len(t) >= 2` làm mất chữ số `"1"`, `"2"`, và coi `"co"` là stopword làm mất chữ `"cơ"` trong `"cơ điện tử"`.
   - `retrieval.py:357`: `expand_natural_query` tự nối `"địa điểm phòng nộp"` cho mọi câu có chữ `"phòng"`, kéo thông báo nộp KLTN tại `X02.02` lên đầu.
5. **RC5 — 6 bộ nhận diện thực thể rời rạc, mâu thuẫn nhau:**
   - `classify_query_intent` (`retrieval.py:271`) không bắt mẫu `"ai phụ trách"` (thiếu chữ `"là"`), khiến `requires_verified_internal_source` trả `False`.
   - Khi có `"ai là..."`, `_allowed_entity_types_for_intent` (`retrieval.py:778`) chỉ giữ `{"nhan_su"}`, xóa sạch kết quả `phong_ban`.
   - `EntityMemory` lưu thực thể lấy nhầm (`X03.07` / `X02.02`) vào bộ nhớ phiên, làm hỏng các câu hỏi nối tiếp (*"dẫn mình tới đó"*).
6. **RC6 — Ép khuôn câu trả lời vị trí (`_structured_direct_answer`) & Grounding mù thực thể:**
   - `_structured_direct_answer` (`db_tools.py:662`) luôn trả lời `"Dạ, Phòng ... nằm tại ..."` cho mọi câu hỏi về `phong_ban`, bỏ qua câu hỏi *"Ai phụ trách?"* hay *"Chức năng là gì?"*.
   - `HybridRetriever._rerank` (`retrieval.py:593`) cộng `1/(60+rank)` (~0.016) với `0.35 * overlap`, làm mất tác dụng xếp hạng BM25/Vector.

---

## 3. Thiết kế Kiến trúc Chi tiết (Phương án B)

### 3.1. Tầng 1: `QueryNormalizer` & `IntentSlotExtractor` (`src/entity_resolver.py`)
Mọi câu hỏi/lệnh nói đi vào hệ thống (cả Q&A lẫn Navigation) đều được chuẩn hóa qua `QueryNormalizer`:
1. **Chuẩn hóa chuỗi & Token (`normalize_tokens`):**
   - Unicode NFC -> chữ thường -> chuyển `đ/Đ -> d` -> bỏ dấu tổ hợp.
   - **Tách ranh giới chữ-số hai chiều** (trừ mã phòng chuẩn `X03.01A`, `X02.02` được trích xuất riêng và giữ cả dạng liền lẫn tách):
     - `"CNC2" -> "cnc 2"`, `"3D" -> "3 d"` (hoặc giữ song song `"3d"` và `"3 d"`).
   - **Quy đổi số đếm tiếng Việt sau danh từ phòng/xưởng/máy:** `"cnc một" -> "cnc 1"`, `"cnc hai" -> "cnc 2"`, `"lầu ba" -> "lau 3"`.
   - **Bảo toàn chữ số đơn (`"1"`, `"2"`, `"3"`)** và từ khóa chuyên ngành **`"co"` (`"cơ"` trong `"cơ khí"`, `"cơ điện tử"`, `"cơ sở"`)**.
   - **Bộ từ dừng theo ngữ cảnh thực thể (`ENTITY_STOP_WORDS`):** Loại bỏ từ để hỏi và đại từ giao tiếp khỏi quá trình chấm điểm thực thể: `{"ai", "la", "gi", "nao", "o", "dau", "minh", "ban", "em", "anh", "chi", "ad", "adam", "cho", "hoi", "xin", "vui", "long", "hay", "dan", "dua", "chi", "duong", "den", "toi", "di", "qua", "sang", "gap", "tim", "can", "muon", "phu", "trach", "quan", "ly", "cua", "thuoc", "khoa", "truong"}`.
2. **Trích xuất Slot câu hỏi (`QuerySlot`):**
   - `ask_who`: `"ai phụ trách"`, `"ai quản lý"`, `"do ai phụ trách"`, `"thầy cô nào phụ trách"`, `"ai là trưởng"`, `"người phụ trách"`, `"ai đứng đầu"`.
   - `ask_where`: `"ở đâu"`, `"nằm ở đâu"`, `"tầng mấy"`, `"lầu mấy"`, `"nhà nào"`, `"phòng nào"`, `"vị trí"`.
   - `ask_func`: `"chức năng"`, `"dùng để làm gì"`, `"học môn gì"`, `"thực hành gì"`, `"thiết bị gì"`.
   - `ask_contact`: `"email"`, `"số điện thoại"`, `"liên hệ"`.
   - `guide`: có động từ dẫn đường (`"dẫn"`, `"đưa"`, `"chỉ đường"`, `"đi tới"`, `"đi đến"`...).
3. **Phân loại danh từ đầu ngữ phòng (`RoomCategoryHint`):**
   - `HEAD_OFFICE`: nhắc tới `"trưởng khoa"`, `"phó trưởng khoa"`, `"trưởng bộ môn"`, `"chủ nhiệm bộ môn"`.
   - `DEPT_OFFICE`: nhắc tới `"phòng bộ môn"`, `"văn phòng bộ môn"`, `"bộ môn"` (không kèm từ khóa lab).
   - `LAB_WORKSHOP`: nhắc tới `"phòng thí nghiệm"`, `"ptn"`, `"phòng thực hành"`, `"pth"`, `"xưởng"`, `"lab"`, `"trung tâm"`.
   - `ADMIN_OFFICE`: nhắc tới `"giáo vụ"`, `"văn phòng khoa"`.

### 3.2. Tầng 2: `Unified EntityResolver` & Suy luận Quan hệ (`src/entity_resolver.py`)
Khởi tạo trong RAM từ `khoa_co_khi.db` (tự động reload nếu DB thay đổi):
1. **Nguyên tắc vàng:** Việc khớp thực thể (`phong_ban`, `bo_mon`, `nhan_su`) **CHỈ** được phép so khớp trên:
   - `code` (`ma_phong`, `ma_bo_mon`) — Trọng số cao nhất (`1.0`).
   - `canonical_name` (`ten_tieng_viet`, `ho_ten`) — Trọng số (`0.95`).
   - `aliases` (danh sách bí danh đã kiểm duyệt) — Trọng số (`0.90`).
   - **TUYỆT ĐỐI KHÔNG** khớp thực thể trên trường mô tả tự do (`chuc_nang`, `ghi_chu`, `mo_ta`).
2. **Đồ thị quan hệ Thực thể (`Relational Graph`):**
   - Mỗi `phong_ban` liên kết tường minh với:
     - `room_role`: `'head_office'` (Phòng Trưởng khoa / Phó trưởng khoa / Trưởng bộ môn / Văn phòng Bộ môn), `'admin_office'` (Giáo vụ), hoặc `'lab'` (PTN / PTH / Xưởng).
     - `bo_mon_id`: ID bộ môn chủ quản (ví dụ `X03.06`, `X03.03`, `X03.04`, `X03.05`, `X03.07`, `X03.10` thuộc `Bộ môn Cơ điện tử` / `Cơ sở Thiết kế máy` / `Công nghệ Chế tạo máy`).
     - `head_staff`: Danh sách giảng viên (`nhan_su`) có `phong_ban_id = phong_ban.id` hoặc giữ chức vụ Trưởng/Phó tại phòng/bộ môn đó.
3. **Cơ chế phân giải 4 mức (`EXACT`, `NEAR`, `AMBIGUOUS`, `NONE`):**
   - **`EXACT`:** Khớp mã phòng (`X03.06`), hoặc khớp 100% một `canonical_name` / `alias` duy nhất (ví dụ `"phòng thực hành cnc 2"` / `"phòng cnc2"` -> `X03.11`).
   - **`NEAR` (Near-Entity Relational Resolution):**
     - Khi người dùng hỏi một tên phòng gần đúng không tồn tại nguyên văn (ví dụ: *"phòng bộ môn cơ điện tử"*):
       1. Nhận diện thực thể bộ môn đích: `Bộ môn Cơ điện tử` (`bo_mon_id=3`) và `RoomCategoryHint = DEPT_OFFICE`.
       2. Tìm các `phong_ban` liên kết với `bo_mon_id=3` có `room_role == 'head_office'` -> duy nhất **`X03.06 - Phòng Trưởng bộ môn Cơ điện tử`**!
       3. Các phòng `X03.03`, `X03.07` có `room_role == 'lab'` bị xếp sau `head_office` khi câu hỏi tìm `DEPT_OFFICE` / `HEAD_OFFICE`.
       4. Trả về `status = "NEAR"`, `entity = X03.06`, `near_reason = "dept_office_to_head_office"`.
   - **`AMBIGUOUS`:** Khi truy vấn khớp ngang điểm nhiều phòng cùng vai trò (ví dụ *"phòng phó trưởng khoa"* -> `X03.02A`, `X03.02B`; *"phòng CNC"* -> `X03.09`, `X03.11`).
   - **`NONE`:** Không có thực thể nào vượt ngưỡng tối thiểu.

### 3.3. Tầng 3: `Relational FactAssembler` (`src/db_tools.py` & `src/entity_resolver.py`)
Khi `EntityResolver` tìm thấy `phong_ban`, `bo_mon`, hoặc `nhan_su`, `FactAssembler` thực hiện truy vấn JOIN:
```sql
SELECT pb.*, bm.ten_bo_mon, bm.truong_bo_mon,
       ns.ho_ten AS truong_phong_ho_ten, ns.hoc_vi AS truong_phong_hoc_vi,
       ns.chuc_vu AS truong_phong_chuc_vu, ns.email AS truong_phong_email
FROM phong_ban pb
LEFT JOIN bo_mon bm ON ...
LEFT JOIN nhan_su ns ON ns.phong_ban_id = pb.id
```
Và sinh câu trả lời trực tiếp (`direct_answer`) **đúng với `QuerySlot` người dùng hỏi**:
- **Nếu `slot == ask_who` (Hỏi ai phụ trách):**
  - Nếu `match_status == "NEAR"` (ví dụ hỏi *"ai phụ trách phòng bộ môn cơ điện tử?"*):
    > *"Dạ, Khoa Cơ khí có **Phòng Trưởng bộ môn Cơ điện tử** tại phòng **X03.06** (Nhà X, Lầu 3), do **Tiến sĩ Lê Ngọc Trân** (Trưởng bộ môn Cơ điện tử) phụ trách ạ."*
  - Nếu phòng có giảng viên phụ trách cụ thể (`X03.06` -> `TS. Lê Ngọc Trân`, `X03.08` -> `PGS.TS. Nguyễn Khoa Triều`, `X02.02` -> `PGS.TS. Đặng Hoàng Minh`, `X03.01B` -> `PGS.TS. Nguyễn Thanh Nam`...): nêu rõ **Học vị + Họ tên + Chức vụ + Mã phòng + Vị trí**.
  - Nếu phòng thí nghiệm/thực hành do Bộ môn quản lý chung (`X03.07`, `X03.09`, `X03.11`...): nêu rõ đơn vị quản lý trực tiếp (`Bộ môn ...`) kèm thông tin Trưởng bộ môn phụ trách chung.
- **Nếu `slot == ask_where` (Hỏi vị trí):** Nêu rõ Mã phòng, Tên phòng, Tòa nhà, Tầng và người/đơn vị phụ trách.
- **Nếu `slot == ask_func` (Hỏi chức năng/thiết bị):** Nêu rõ Tên phòng, Mã phòng và `chuc_nang` chi tiết.

### 3.4. Tầng 4: Chuẩn hóa FTS5 (`src/database_schema.py`) & Cải tiến `HybridRetriever` (`src/retrieval.py`)
1. **Chuẩn hóa `knowledge_fts`:**
   - Trong `database_schema.py:refresh_fts()`, trước khi `INSERT INTO knowledge_fts(title, content, ...)`, áp dụng hàm `fold_fts_text()` (chuyển `đ/Đ -> d` và tách chữ-số `CNC2 -> CNC 2`) cho cột index hoặc lưu song song bản gốc + bản đã fold `đ->d` trong `title` và `content` của `knowledge_fts` (trong khi `knowledge_Sync_log` / bảng gốc vẫn giữ nguyên tiếng Việt có dấu đẹp để hiển thị).
   - Nhờ đó, `MATCH '"dien"'` hay `MATCH '"cnc" AND "2"'` sẽ khớp 100% `nhan_su`, `phong_ban`, `nganh_dao_tao`, và `web_document_chunk`.
2. **Sửa `retrieval.py`:**
   - Sửa `_STOP_WORDS`: Bỏ `"co"` khỏi `_STOP_WORDS`; thêm `"ai"`, `"minh"` vào stopwords truy vấn khi tìm phòng.
   - Sửa `_query_terms`: Giữ lại token số đơn (`"1"`, `"2"`, `"3"`) và tách chữ-số (`"cnc2"` -> `["cnc", "2"]`).
   - Sửa `expand_natural_query`: Gỡ bỏ việc tự động chèn `"địa điểm phòng nộp"` khi câu chỉ nhắc tới `"phòng"` (chỉ mở rộng khi câu hỏi có từ `"nộp"`, `"hồ sơ"`, `"khóa luận"`, `"đồ án"`).
   - Sửa `_allowed_entity_types_for_intent`: Khi câu hỏi vừa hỏi người (`"ai"`) vừa nhắc tới phòng/bộ môn/trung tâm, cho phép cả `{"nhan_su", "phong_ban", "bo_mon", "trung_tam"}`.
   - Sửa `_rerank`: Tăng trọng số RRF (`1.0 / (10 + rank)`) và cộng điểm thưởng lớn (`+0.50`) cho tài liệu có `entity_id` trùng với kết quả của `EntityResolver`.

### 3.5. Tầng 5: An toàn Điều hướng (`src/navigation/room_registry.py` & `src/navigation/intent_router.py`)
1. **Đồng bộ `RoomRegistry`:**
   - `fold_tokens()` tách chữ dính số (`"CNC2" -> "cnc 2"`, `"3D" -> "3 d"`) và đổi số đếm tiếng Việt sau tên phòng (`"cnc hai" -> "cnc 2"`).
   - Đồng bộ dữ liệu `X03.06` và `X03.10`:
     - `X03.06`: `Phòng Trưởng bộ môn Cơ điện tử` (aliases: `["truong bo mon co dien tu", "van phong bo mon co dien tu", "bo mon co dien tu", "phong bo mon co dien tu", "tbm co dien tu", "le ngoc tran"]`).
     - `X03.10`: `PTN. Đo Lường` (aliases: `["ptn do luong", "phong thi nghiem do luong", "do luong", "phong do luong"]`).
2. **Chốt chặn an toàn trong `NavigationIntentRouter.route()` (`intent_router.py:488`):**
   - Khi câu nói có động từ dẫn đường rõ ràng (`has_guide_verb == True` hoặc `has_replace_verb == True`) và không phải là câu hỏi thông tin (`_is_informational_question == False`), nếu `room_match.status == "NONE"`, **BẮT BUỘC trả về `IntentKind.CLARIFY_ROOM`** (yêu cầu người dùng nói rõ tên phòng hoặc mã phòng trên Lầu 3), **TUYỆT ĐỐI KHÔNG** đẩy sang `QA_CHAT` để LLM bịa câu trả lời!
   - Lưu ý giữ nguyên các ngoại lệ đã kiểm thử trong bộ test điều hướng (ví dụ: câu hỏi thông tin *"Phòng X03.08 dạy môn gì?"*, *"Cô Dung ở đâu?"*, *"Phòng nào dùng máy CNC?"* không có `has_guide_verb` nên vẫn đi vào `QA_CHAT`).
