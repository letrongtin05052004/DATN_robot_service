# Kế hoạch Xây dựng Hệ Cơ sở Dữ liệu & Cơ chế Tự Truy xuất (Autonomous Tool Calling) cho Robot Adam - Khoa Cơ Khí IUH

## Tổng quan mục tiêu
Xây dựng một hệ thống cơ sở dữ liệu chuyên biệt về **Khoa Công nghệ Cơ khí - IUH** (phòng ban, giảng viên, ngành đào tạo, thủ tục học vụ) và trang bị các **Tools (Function Calling)** để mô hình **Qwen 2.5 (Ollama)** có thể tự phân tích câu hỏi, tự chủ động truy cập vào CSDL lấy đúng thông tin và tổng hợp câu trả lời chính xác, độ trễ thấp, phục vụ tương tác giọng nói trên Robot Adam.

---

## User Review Required

> [!IMPORTANT]
> **Về mô hình LLM trên Ollama:**
> Tính năng Tool Calling (Function Calling) hoạt động tốt nhất trên mô hình **`qwen2.5:3b`** hoặc **`qwen2.5:7b`**. Hiện tại trong `config.py` dự án đang cấu hình `qwen2.5:3b`. Chúng tôi sẽ thiết kế thêm một lớp **Fallback Router** để đảm bảo ngay cả khi mô hình phản hồi chậm hoặc không trigger tool, hệ thống vẫn tự động tra cứu chính xác không bị trễ.

> [!NOTE]
> **Định dạng cơ sở dữ liệu:**
> - Sử dụng **SQLite (`khoa_co_khi.db`)** làm kho dữ liệu cấu trúc (phòng ban, nhân sự, ngành học) vì truy vấn dưới 1ms, chính xác 100%, dễ mở file sửa bằng các tool giao diện (như *DB Browser for SQLite*).
> - Giữ **ChromaDB** cho các đoạn văn bản dài (lịch sử khoa, mô tả chi tiết, hướng dẫn sinh viên).

---

## Kiến trúc Hệ thống

```mermaid
flowchart TD
    User([Người dùng / Giọng nói]) --> ASR[Chuẩn hóa ASR & Input]
    ASR --> LLM[Qwen 2.5 Ollama Engine]
    
    subgraph Autonomous Tools Engine
        LLM -->|AI tự quyết định gọi Tool| ToolRouter{Lựa chọn Tool}
        ToolRouter -->|Tra cứu phòng / lab / xưởng| T1[tra_cuu_phong_ban]
        ToolRouter -->|Tra cứu thầy cô / ban chủ nhiệm| T2[tra_cuu_giang_vien]
        ToolRouter -->|Tra cứu ngành học / tuyển sinh| T3[tra_cuu_nganh_hoc]
        ToolRouter -->|Tra cứu thông tin chung / quy chế| T4[tra_cuu_van_ban_khoa]
    end
    
    subgraph Database Layer
        T1 --> DB[(SQLite: khoa_co_khi.db)]
        T2 --> DB
        T3 --> DB
        T4 --> VDB[(ChromaDB: vector_db)]
    end
    
    DB --> Output[Dữ liệu kết quả]
    VDB --> Output
    Output --> LLM
    LLM --> FinalAnswer[Câu trả lời ngắn gọn, chuẩn xác]
    FinalAnswer --> Speaker([Loa phát âm thanh / Màn hình])
```

---

## Proposed Changes

### Component 1: Cơ sở Dữ liệu Cấu trúc (Database Layer)

Tạo CSDL SQLite và công cụ import tự động từ Excel/CSV có sẵn.

#### [NEW] [`src/init_database.py`](file:///d:/robot_service/AI%20ADAM/src/init_database.py)
- Khởi tạo file CSDL SQLite tại `AI ADAM/data/khoa_co_khi.db`.
- Tạo các bảng chuẩn hóa:
  - `phong_ban`: `ma_phong`, `ten_tieng_viet`, `ten_tieng_anh`, `toa_nha`, `tang`, `chuc_nang`, `nguoi_phu_trach`.
  - `nhan_su`: `ho_ten`, `hoc_ham_hoc_vi`, `chuc_vu`, `bo_mon`, `email`, `phong_lam_viec`.
  - `nganh_dao_tao`: `ma_nganh`, `ten_nganh`, `he_dao_tao`, `to_hop_xet_tuyen`, `mo_ta`, `co_hoi_viec_lam`.
- Tự động nạp dữ liệu từ:
  - `Danh_sach_phong (1).xlsx` (đã có sẵn trong thư mục).
  - `mechanical_admission_data.csv`.
  - Dữ liệu chuẩn ban chủ nhiệm khoa & các bộ môn Khoa Cơ khí IUH.

---

### Component 2: Bộ Công cụ Truy xuất (AI Tool Functions)

Định nghĩa các LangChain Tools có docstring rõ ràng để Qwen hiểu ngữ cảnh và tự quyết định khi nào cần gọi.

#### [NEW] [`src/db_tools.py`](file:///d:/robot_service/AI%20ADAM/src/db_tools.py)
- Triển khai các tool với decorator `@tool`:
  1. `tra_cuu_phong_ban(tu_khoa: str)`: Tìm kiếm linh hoạt mã phòng (X03.04), tên phòng (Tự động hóa, Trưởng khoa), tòa nhà, lầu.
  2. `tra_cuu_giang_vien(tu_khoa: str)`: Tìm theo tên thầy/cô, chức vụ (Trưởng khoa, Trưởng bộ môn), bộ môn (Cơ điện tử, Chế tạo máy).
  3. `tra_cuu_nganh_dao_tao(tu_khoa: str)`: Tra cứu thông tin ngành học, tổ hợp môn, định hướng nghề nghiệp.
  4. `tra_cuu_tai_lieu_chung(cau_hoi: str)`: Truy xuất Semantic Search qua ChromaDB cho các văn bản giới thiệu, quy chế dài.

---

### Component 3: Nâng cấp Trợ lý AI Adam (`AdmissionAssistant`)

Nâng cấp bộ não của Robot để tích hợp Tool Calling và đảm bảo tốc độ phản hồi giọng nói.

#### [MODIFY] [`src/assistant.py`](file:///d:/robot_service/AI%20ADAM/src/assistant.py)
- Khởi tạo mô hình Qwen với `.bind_tools([tra_cuu_phong_ban, tra_cuu_giang_vien, tra_cuu_nganh_dao_tao, tra_cuu_tai_lieu_chung])`.
- Xử lý chu trình đàm thoại:
  - Nhận câu hỏi đã chuẩn hóa qua `normalize_asr_text`.
  - Nếu câu hỏi chào hỏi xã giao $\rightarrow$ AI trả lời trực tiếp không gọi CSDL.
  - Nếu câu hỏi cần thông tin Khoa $\rightarrow$ AI tự sinh `tool_calls`, hệ thống tự chạy truy vấn SQLite/Chroma và trả kết quả về cho AI tổng hợp thành 1–2 câu ngắn.
  - Hỗ trợ **Fallback Router**: Nếu model không trigger tool nhưng câu hỏi chứa mã phòng/từ khóa rõ ràng, hệ thống tự kích hoạt tool tương ứng để không bỏ sót.

#### [MODIFY] [`src/config.py`](file:///d:/robot_service/AI%20ADAM/src/config.py)
- Bổ sung đường dẫn cấu hình:
  - `SQLITE_DB_PATH = os.path.join(DATA_DIR, "khoa_co_khi.db")`

---

## Verification Plan

### Automated Tests
1. **Kiểm tra khởi tạo Database**:
   - Chạy script: `.\venv\Scripts\python.exe src/init_database.py`
   - Xác nhận bảng `phong_ban`, `nhan_su`, `nganh_dao_tao` đã được nạp đầy đủ từ Excel và dữ liệu chuẩn.
2. **Kiểm tra truy vấn đơn lẻ của từng Tool**:
   - Chạy script test unit: `.\venv\Scripts\python.exe -c "from src.db_tools import tra_cuu_phong_ban; print(tra_cuu_phong_ban.invoke({'tu_khoa': 'X03.04'}))"`
3. **Kiểm tra toàn diện AI Tool Calling**:
   - Chạy thử câu hỏi qua `AdmissionAssistant`:
     - Test 1 (Tra phòng): *"Phòng thực hành Cơ điện tử ở đâu?"* $\rightarrow$ AI tự gọi `tra_cuu_phong_ban` và trả về phòng X03.03.
     - Test 2 (Tra nhân sự): *"Ai là Trưởng khoa Cơ khí?"* $\rightarrow$ AI tự gọi `tra_cuu_giang_vien` và trả về thông tin thầy Trưởng khoa.
     - Test 3 (Xã giao): *"Chào bạn, bạn tên gì?"* $\rightarrow$ AI trả lời ngay mà không gọi CSDL.

### Manual Verification
- Chạy giao diện terminal `python main.py` và kiểm tra phản hồi của Robot Adam trong thời gian thực.
