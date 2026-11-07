# 🤖 DỰ ÁN ROBOT TRỢ LÝ THÔNG MINH KHOA CÔNG NGHỆ CƠ KHÍ - IUH (AI ADAM)

> **Hệ thống Robot Trợ lý ảo AI tương tác đa phương thức (Multimodal AI Robot Service)** phục vụ tư vấn tuyển sinh, định hướng đào tạo và hướng dẫn vị trí các phòng ban, phòng thí nghiệm, xưởng thực hành cho **Khoa Công nghệ Cơ khí – Trường Đại học Công nghiệp TP.HCM (IUH)**.

---

## 📑 MỤC LỤC

1. [Tổng quan Dự án](#-1-tổng-quan-dự-án)
2. [Sơ đồ Kiến trúc Hệ thống Phân tán](#-2-sơ-đồ-kiến-trúc-hệ-thống-phân-tán)
3. [Cấu trúc Thư mục Toàn bộ Dự án](#-3-cấu-trúc-thư-mục-toàn-bộ-dự-án)
4. [Chi tiết Các Phân hệ Thành phần](#-4-chi-tiết-các-phân-hệ-thành-phần)
   - [4.1. Phân hệ Thị giác Máy tính (`Computer_vision_1`)](#41-phân-hệ-thị-giác-máy-tính-computer_vision_1)
   - [4.2. Phân hệ Âm thanh Phần cứng (`Audio_service`)](#42-phân-hệ-âm-thanh-phần-cứng-audio_service)
   - [4.3. Phân hệ Bộ não Trí tuệ Nhân tạo (`AI ADAM`)](#43-phân-hệ-bộ-não-trí-tuệ-nhân-tạo-ai-adam)
   - [4.4. Phân hệ Giao diện Biểu cảm Robot Tablet (`Adam_face_tablet`)](#44-phân-hệ-giao-diện-biểu-cảm-robot-tablet-adam_face_tablet)
5. [Giao thức Mạng & Bản đồ Giao tiếp (MQTT & HTTP)](#-5-giao-thức-mạng--bản-đồ-giao-tiếp)
6. [Quy trình Hoạt động Toàn diện (End-to-End Lifecycle)](#-6-quy-trình-hoạt-động-toàn-diện-end-to-end-lifecycle)
7. [Hướng dẫn Cài đặt & Chuẩn bị Môi trường](#-7-hướng-dẫn-cài-đặt--chuẩn-bị-môi-trường)
8. [Quy trình Khởi chạy & Vận hành Hệ thống](#-8-quy-trình-khởi-chạy--vận-hành-hệ-thống)
9. [Giám sát Thời gian Thực & Xử lý Sự cố (Troubleshooting)](#-9-giám-sát-thời-gian-thực--xử-lý-sự-cố)

---

## 🌟 1. TỔNG QUAN DỰ ÁN

Robot **ADAM** là một hệ sinh thái kết hợp chặt chẽ giữa **Phần cứng Nhúng (Edge Embedded System trên Raspberry Pi 5)** và **Bộ não Tính toán Hiệu năng cao (AI Server trên Laptop/Workstation)**, cùng giao diện biểu cảm sống động:

* **Tương tác Giọng nói 2 chiều (Full-Duplex Voice)**: Nhận dạng từ khóa đánh thức (Wake Word), lọc nhiễu phần cứng chuyên sâu cho Micro I2S INMP441, chuyển giọng nói thành văn bản (STT), tổng hợp giọng nói tiếng Việt mượt mà (TTS).
* **Bộ não AI RAG (Retrieval-Augmented Generation)**: Chạy mô hình ngôn ngữ lớn (LLM `qwen2.5:3b` / `llama3.2`) kết hợp cơ sở dữ liệu véc-tơ ChromaDB (Model `mxbai-embed-large`), đảm bảo nguyên tắc **Zero-Hallucination** (tuyệt đối không bịa đặt, chỉ trả lời theo dữ liệu chính xác của Khoa Cơ khí IUH).
* **Thị giác Máy tính Thông minh (Computer Vision)**: Camera AI theo dõi khuôn mặt thời gian thực (Face Tracking), nhận diện trạng thái cảm xúc (Vui vẻ, Buồn, Giận dữ, Ngạc nhiên, Trung tính) để AI điều chỉnh giọng điệu và thái độ phản hồi thích hợp.
* **Biểu cảm Robot Chân thực (Facial Animation)**: Màn hình Avatar HTML5 / Flutter Tablet tái hiện 19 sắc thái biểu cảm, cử động mắt liếc theo người đối diện và khẩu hình miệng mấp máy đồng bộ hoàn hảo với âm thanh phát ra loa.

---

## 🏗 2. SƠ ĐỒ KIẾN TRÚC HỆ THỐNG PHÂN TÁN

```mermaid
flowchart TB
    subgraph EDGE_PI5["🍓 RASPBERRY PI 5 (Edge Hardware Node)"]
        direction TB
        subgraph VISION_MODULE["📷 Computer_vision_1"]
            CAM[Camera CSI / USB] --> PICAM[Picamera2 / GStreamer]
            PICAM --> FACE_FER[Face Tracking & Emotion FER]
        end

        subgraph AUDIO_MODULE["🔊 Audio_service"]
            MIC[Micro I2S INMP441] --> ALSA_CHAIN[Chuỗi ALSA 5-Layer DSP]
            ALSA_CHAIN --> VAD[VAD & SoX Noise Red]
            VAD --> AUDIO_IN_PUB[Audio Record 16kHz PCM]
            
            AUDIO_OUT_SUB[Loa I2S MAX98357A] <-- DAC_AMP[I2S Audio Output]
        end

        BROKER[("📡 Mosquitto MQTT Broker\nPort 1883")]
        FACE_FER -->|robot/vision/detections| BROKER
        AUDIO_IN_PUB -->|robot/audio/input| BROKER
        BROKER -->|robot/audio/output| DAC_AMP
        BROKER <-->|robot/audio/status| AUDIO_MODULE
    end

    subgraph NETWORK["🌐 Mạng Nội bộ (Local Area Network - Wi-Fi / Ethernet)"]
        BROKER <====> MQTT_SOCKETS[Giao thức TCP / MQTT Protocol]
    end

    subgraph AI_SERVER["💻 LAPTOP / AI WORKSTATION (Central Brain)"]
        direction TB
        MQTT_SOCKETS <--> PY_MQTT[Paho MQTT Client Hub]
        
        subgraph AI_CORE["🧠 AI ADAM Core Service"]
            PY_MQTT --> VOICE_REC[Voice Listener & ASR Normalizer]
            VOICE_REC --> WAKE_WORD{Wake Word?\n'Chào Adam', 'Adam ơi'...}
            
            WAKE_WORD -- Yes --> STATE_MGR[State Manager & Idle Timer]
            STATE_MGR --> PROMPT_ENG[Prompt Engineering\n+ Cảm xúc người dùng]
            
            subgraph RAG_PIPELINE["📚 RAG & Tri thức Khoa Cơ khí"]
                CHROMA_DB[("ChromaDB Vector Store\n(mechanical_admission_data)")]
                EMBED[Ollama Embeddings\nmxbai-embed-large]
                RETRIEVER[Retriever K=4]
                CHROMA_DB <--> RETRIEVER
            end

            PROMPT_ENG --> RETRIEVER
            RETRIEVER --> LLM_GEN[Ollama LLM\nqwen2.5:3b / llama3.2]
            
            LLM_GEN --> TTS_ENGINE[TTS Stream Engine\nEdge-TTS / gTTS]
            TTS_ENGINE -->|robot/audio/output| PY_MQTT
        end

        subgraph WS_NODE["⚡ WebSocket Server (Port 8765)"]
            WS_SRV[ws_server.py / robot_backend.py]
            PY_MQTT <--> WS_SRV
        end

        subgraph HTTP_CAM["🌐 Avatar Web & Camera Server"]
            CAM_SRV[Camera Server Port 8008]
            STREAMLIT_APP[Streamlit UI Dashboard\nPort 8501]
            PY_MQTT --> CAM_SRV
            CAM_SRV <--> STREAMLIT_APP
        end
    end

    subgraph TABLET_UI["📱 ANDROID TABLET (Gương mặt Robot)"]
        direction TB
        FLUTTER_ENGINE["Adam Face Engine\n19 Emoticons & Animations\n60 FPS Custom Painter"]
        SUBTITLE_WIDGET["SubtitleWidget\nNeon Cyberpunk #00F3FF/#FFA500"]
        SOCKET_CLIENT["RobotSocketService\nAuto-Reconnect (2s)"]
        CONN_BADGE["ConnectionBadge\nQuick IP USB Config"]
        
        SOCKET_CLIENT <--> FLUTTER_ENGINE
        SOCKET_CLIENT --> SUBTITLE_WIDGET
        SOCKET_CLIENT <--> CONN_BADGE
    end

    WS_SRV <== "Cáp USB (USB Tethering / ADB Reverse)\nWebSocket ws://<IP>:8765 (Latency < 1ms)" ==> SOCKET_CLIENT
    STREAMLIT_APP -.->|Hiển thị Avatar Web (Dự phòng)| TABLET_UI
```

---

## 📁 3. CẤU TRÚC THƯ MỤC TOÀN BỘ DỰ ÁN

```text
d:\robot_service\
│
├── 📂 AI ADAM/                          # BỘ NÃO TRÍ TUỆ NHÂN TẠO TRUNG TÂM
│   ├── 📂 data/                         # Cơ sở dữ liệu tri thức gốc
│   │   ├── mechanical_admission_data.csv# Dữ liệu tuyển sinh, ngành học & đề án
│   │   └── db_hash.txt                  # MD5 kiểm soát thay đổi để tự re-index
│   ├── 📂 src/                          # Mã nguồn xử lý AI chính
│   │   ├── assistant.py                 # Chuỗi RAG, Prompt Engineering & LLM
│   │   ├── avatar_html.py               # Render WebGL/SVG/CSS Avatar 3D
│   │   ├── camera_server.py             # Server HTTP:8008 & cầu nối MQTT
│   │   ├── config.py                    # File cấu hình trung tâm (IP, Model, Port)
│   │   ├── db_manager.py                # Xây dựng & quản lý ChromaDB
│   │   ├── tts_stream.py                # Xử lý tổng hợp giọng nói phát ra loa
│   │   ├── voice_listener.py            # Nhận dạng Wake Word & chuẩn hoá tiếng Việt
│   │   └── ws_server.py                 # [MỚI] WebSocket Server (Port 8765) kết nối Tablet
│   ├── 📂 vector_db/                    # Thư mục chứa ChromaDB đã được Embed
│   │   └── chroma_db/                   # File nhị phân véc-tơ của Chroma
│   ├── robot_backend.py                 # [MỚI] DỊCH VỤ CHẠY NỀN STANDALONE CHO ROBOT THỰC TẾ
│   ├── app.py                           # Giao diện Streamlit (Dashboard kiểm thử truyền thống)
│   ├── test_ws.py                       # Script kiểm thử tự động WebSocket Server
│   ├── monitor_chat.ps1                 # Script PowerShell giám sát hội thoại thời gian thực
│   └── requirements.txt                 # Danh sách thư viện Python phía Laptop
│
├── 📂 log/                              # Log tập trung của Laptop backend
│   ├── backend_stdout.log               # Thông tin khởi động và vận hành backend
│   ├── backend_stderr.log               # Lỗi của backend
│   ├── ollama_stdout.log                # Đầu ra của Ollama
│   ├── ollama_stderr.log                # Lỗi và trạng thái Ollama
│   └── voice_listener.log               # Nhật ký âm thanh, Wake Word và hội thoại
│
├── 📂 Audio_service/                    # DỊCH VỤ ÂM THANH PHẦN CỨNG (RASPBERRY PI 5)
│   ├── audio_hardware.py                # Lớp quản lý Micro INMP441 & Loa MAX98357A
│   ├── config.py                        # Cấu hình ALSA, tần số lấy mẫu, ngưỡng VAD
│   ├── setup_alsa.py                    # Script tự động cấu hình chuỗi 5 lớp ALSA DSP
│   ├── check_db.py                      # Công cụ đo âm lượng thời gian thực (RMS/dBFS)
│   ├── test_mic_record.py               # Script ghi âm 5s và test phát lại kiểm tra
│   ├── main.py                          # Tiến trình dịch vụ chính (chạy nền)
│   ├── requirements.txt                 # Danh sách thư viện Python phía Raspberry Pi
│   └── README.md                        # Hướng dẫn chi tiết phân hệ âm thanh ALSA
│
├── 📂 Computer_vision_1/                # THỊ GIÁC MÁY TÍNH (RASPBERRY PI 5)
│   ├── emotion_detection.py             # Nhận diện mặt, cảm xúc, đẩy tọa độ lên MQTT
│   ├── haarcascade_frontalface_default.xml # Trọng số Haar Cascade nhận diện mặt
│   ├── haarcascade_smile.xml            # Trọng số nhận diện nụ cười
│   └── requirements.txt                 # Thư viện OpenCV, Picamera2, FER, MQTT
│
├── 📂 Adam_face_tablet/                 # ỨNG DỤNG FLUTTER HIỂN THỊ MẶT TABLET
│   ├── 📂 apptest/                      # Mã nguồn Flutter cho Android Tablet
│   │   ├── 📂 lib/                      # Core logic Flutter
│   │   │   ├── 📂 adam/                 # AdamFaceEngine & 19 Enum cảm xúc
│   │   │   ├── 📂 screens/              # AdamScreen (giao diện chính) & LoginScreen
│   │   │   ├── 📂 services/             # [MỚI] RobotSocketService (WebSocket Client + Reconnect)
│   │   │   ├── 📂 widgets/              # [MỚI] SubtitleWidget (Neon Cyberpunk), ConnectionBadge
│   │   │   └── main.dart                # Điểm khởi động ứng dụng Flutter
│   │   └── pubspec.yaml                 # Cấu hình dependencies Flutter (web_socket_channel)
│   └── 📂 emotion of adam/              # Tài nguyên đồ họa, GIF biểu cảm
│
├── 📂 docs/                             # Tài liệu kỹ thuật, sơ đồ, hướng dẫn mở rộng
└── README.md                            # TÀI LIỆU TỔNG QUAN DỰ ÁN (FILE NÀY)
```

---

## 🔍 4. CHI TIẾT CÁC PHÂN HỆ THÀNH PHẦN

### 4.1. Phân hệ Thị giác Máy tính (`Computer_vision_1`)
* **Thiết bị chạy**: Raspberry Pi 5.
* **Phần cứng**: Camera CSI (Sony IMX219 / IMX708) hoặc Webcam USB.
* **Các cơ chế mở luồng Camera linh hoạt**:
  1. Thử `Picamera2` với chuẩn màu `RGB888` để đạt hiệu năng phần cứng tối đa trên Pi 5.
  2. Tự động fallback sang GStreamer Pipeline: `libcamerasrc ! video/x-raw ! videoconvert ! appsink`.
  3. Tự động fallback sang chuẩn `cv2.VideoCapture(0)` nếu cắm Webcam thông thường.
* **Xử lý AI**:
  - Dò tọa độ tâm khuôn mặt chuẩn hóa: $x \in [-1.0, 1.0]$, $y \in [-1.0, 1.0]$.
  - Dự đoán 5 nhóm cảm xúc cốt lõi: `happy`, `sad`, `angry`, `surprise`, `neutral`.
* **Truyền tin**: Đóng gói JSON và Publish liên tục lên topic `robot/vision/detections`; gaze được chọn mục tiêu, làm mượt EMA, áp dụng dead-zone/giới hạn biên và đánh nhịp 12 Hz trước khi chuyển tới tablet.

### 4.2. Phân hệ Âm thanh Phần cứng (`Audio_service`)
* **Thiết bị chạy**: Raspberry Pi 5.
* **Phần cứng**:
  - Micro I2S: INMP441 (Omnidirectional, 24-bit).
  - Mạch khuếch đại & Loa: MAX98357A I2S Class D DAC Amp (3W).
* **Kiến trúc ALSA 5-Layer DSP độc quyền**:
  1. `inmp441_hw`: Truy xuất I2S qua ALSA card ID `sndrpigooglevoi`, device 0 (S32_LE, 48 kHz, stereo).
  2. `inmp441_dsnoop`: Chia sẻ capture với `period_size 256` / `buffer_size 4096`.
  3. `inmp441_clean`: Chỉ lấy kênh vật lý 0 với hệ số `1.0`; không trộn kênh 1.
  4. `inmp441_boost`: Softvol `Mic Boost` từ `-5 dB` đến `+12 dB`; mốc kiểm chứng dùng `10 dB`.
  5. `boosted_mic`: Cấp luồng PCM chuẩn S16_LE cho Python.
* **Quy trình xử lý âm thanh đầu vào**:
  - **Pop Trim**: Bỏ `0.25 s` đầu khi mở mic để tránh transient I2S.
  - **SoX Noise Reduction**: Mặc định tắt; chỉ bật thử nghiệm qua `ADAM_AUDIO_NOISE_REDUCTION=1`, profile được tạo riêng cho recorder.
  - **VAD (Voice Activity Detection)**: Cắt đúng đoạn người nói, nén thành gói WAV 16kHz Mono 16-bit gửi lên `robot/audio/input`.
* **Phát âm thanh đầu ra**:
  - Nhận luồng âm thanh từ Laptop qua `robot/audio/output`, giải mã và stream trực tiếp ra loa MAX98357A.

**Mốc mic ổn định — người nói trực tiếp, Pi `192.168.1.121`:**

| WAV 16 kHz mono PCM16 | RMS PCM16 | Peak PCM16 | Clipping |
| --- | ---: | ---: | ---: |
| `test_mic_record.py`, 2026-10-12 22:37 +07 | 914.6 (`-31.08 dBFS`) | 5043 (`-16.26 dBFS`) | 0% |
| `main.py` → MQTT, 2026-10-13 01:12 +07 | 1019.2 (`-30.14 dBFS`) | 8740 (`-11.48 dBFS`) | 0% |

RMS live cao hơn mẫu tay `11.4%`; cùng đường `boosted_mic`, không clipping.
Service VAD base `180 RMS`, gửi một WAV `11.072 s` qua MQTT; hai segment trả lời
ACK `played`. **Giữ gain/route/threshold hiện tại**; giọng TTS phát qua loa yếu
hơn người nói trực tiếp, không dùng nó để ép tăng gain mic. Đây là baseline mic,
chưa phải `PASS` STT/subtitle/E2E tổng. WAV đối chiếu:
`../artifacts/test_record_pi_manual_20261012.wav` và
`../artifacts/user_live_20261013.wav`; log:
`../artifacts/user_live_20261013_journal.log`. Cách kiểm lại và hash WAV:
`../Audio_service/README.md`; báo cáo chi tiết: `unclipping.md`. Các WAV chưa
được Git theo dõi, log `.log` bị bỏ qua; sao lưu khi chuyển máy.

### 4.3. Phân hệ Bộ não Trí tuệ Nhân tạo (`AI ADAM`)
* **Thiết bị chạy**: Laptop / PC AI Server (Kết nối WiFi với Pi 5, nối USB Tethering tới Tablet).
* **Mô hình nền tảng**:
  - LLM local mặc định: `qwen2.5:3b` chạy qua **Ollama**.
  - LLM cloud tùy chọn: `deepseek-flash` qua API; bộ định tuyến ưu tiên local và tự quay về Qwen nếu API lỗi.
  - Embeddings: `mxbai-embed-large` cho khả năng tìm kiếm ngữ nghĩa tiếng Việt chính xác.
* **Cơ chế RAG Zero-Hallucination**:
  - Nạp dữ liệu tuyển sinh, các ngành kỹ thuật (Cơ điện tử, Kỹ thuật Cơ khí, Chế tạo máy, Ô tô, Robot...), vị trí các phòng ban/xưởng thực hành nhà X (X03, X05...) vào ChromaDB.
  - Phản hồi ngắn gọn (1-2 câu, 25-30 từ) phù hợp cho màn hình robot và đọc giọng nói.
* **Hiệu đính giọng nói tiếng Việt (ASR Normalizer)**:
  - Tự động sửa các lỗi nhận diện âm học phổ biến: *"tuyết sinh"* $\rightarrow$ *"tuyển sinh"*, *"cơ điện tự"* $\rightarrow$ *"Cơ điện tử"*, *"ích 0 3 chấm 0 1"* $\rightarrow$ *"X03.01"*.
* **Cơ chế Đồng cảm (Empathetic Response)**:
  - Tiếp nhận trường `emotion` từ camera. Nếu người dùng vui vẻ $\rightarrow$ robot hào hứng; nếu người dùng buồn bã $\rightarrow$ robot ân cần, chia sẻ.
* **Bộ nhớ hội thoại theo phiên (In-memory Conversation Session)**:
  - Ghi nhớ một số lượt gần nhất và các thực thể đang được hỏi như giảng viên, bộ môn, ngành và phòng.
  - Phân giải câu hỏi tiếp nối như “phòng đó ở đâu?” thành câu đầy đủ, sau đó truy vấn lại SQLite/RAG; lịch sử không được dùng làm nguồn sự thật.
  - Tạo phiên mới khi người dùng đánh thức robot và xóa hoàn toàn bộ nhớ khi tạm biệt, hết thời gian chờ hoặc backend dừng.
  - Bộ nhớ chỉ tồn tại trong RAM, không ghi lịch sử hội thoại lâu dài xuống SQLite.
* **[MỚI] Dịch vụ Chạy nền Standalone (`robot_backend.py`)**:
  - Không phụ thuộc vào giao diện Web Streamlit, tối ưu hóa độ trễ phản hồi.
  - Khi chạy bằng `python robot_backend.py`, chương trình tự chuyển sang Python 3.12 trong `venv`, kiểm tra và tự khởi động Ollama nếu cần.
  - Quản lý luồng âm thanh tuần tự: sinh câu từ LLM $\rightarrow$ tải trước audio TTS $\rightarrow$ bắn lệnh phát loa Pi 5 qua MQTT đồng thời stream phụ đề và khẩu hình miệng tới Tablet qua WebSocket.
* **[MỚI] WebSocket Server thời gian thực (`src/ws_server.py`)**:
  - Chạy trên cổng `8765`, bind `0.0.0.0` hỗ trợ mạng USB Tethering / LAN.
  - Broadcast sự kiện tức thì: biểu cảm khuôn mặt, gaze, khẩu hình môi, phụ đề Neon và nhận hành động chạm đánh thức từ Tablet.

### 4.4. Phân hệ Giao diện Biểu cảm Robot Tablet (`Adam_face_tablet`)
* **Thiết bị chạy**: Android Tablet hoặc màn hình cảm ứng gắn trước robot.
* **Công nghệ**: Flutter đa nền tảng, render 60 FPS mượt mà.
* **Tính năng nổi bật**:
  - **Chế độ toàn màn hình ngang** (Immersive Sticky Landscape, nền đen tuyệt đối).
  - **Động cơ biểu cảm `AdamFaceEngine`**: Tái hiện 19 sắc thái cảm xúc gốc bằng Vector Canvas mượt mà, hỗ trợ nháy mắt tự nhiên và cử động môi theo nhịp nói.
  - **[MỚI] Dịch vụ `RobotSocketService`**: Tự động kết nối và Reconnect sau mỗi 2 giây khi cắm/rút cáp USB.
  - **[MỚI] Phụ đề Neon Cyberpunk (`SubtitleWidget`)**: Hiển thị phụ đề phát sáng dưới cằm robot (#00F3FF / #FFA500) đồng bộ với giọng đọc, kèm hiệu ứng con trỏ nhấp nháy `▌`.
  - **[MỚI] Huy hiệu kết nối & Cài đặt IP nhanh (`ConnectionBadge`)**: Hiển thị trạng thái Online/Offline, chạm vào để mở hộp thoại đổi IP/Port WebSocket nhanh chóng.
  - **[MỚI] Tương tác Chạm (Touch Interaction)**: Chạm vào khuôn mặt Robot để gửi tín hiệu `wake_up` đánh thức AI.

---

## 📡 5. GIAO THỨC MẠNG & BẢN ĐỒ GIAO TIẾP

Tất cả các thành phần liên lạc thông qua mạng WiFi nội bộ (LAN) và Cáp vật lý USB (USB Tethering):

| Giao thức | Cổng (Port) | Điểm gửi | Điểm nhận | Mô tả chi tiết |
| :--- | :--- | :--- | :--- | :--- |
| **WebSocket** | `8765` | Backend (`robot_backend.py`) | Tablet (`Adam_face_tablet`) | Kênh giao tiếp hai chiều thời gian thực: emotion, speaking, subtitle, touch actions |
| **MQTT** | `1883` | Pi 5 (`Audio_service`) | Laptop (`AI ADAM`) | Topic `robot/audio/input`: Truyền dữ liệu WAV giọng nói |
| **MQTT** | `1883` | Laptop (`AI ADAM`) | Pi 5 (`Audio_service`) | Topic `robot/audio/output`: Truyền dữ liệu TTS phát ra loa |
| **MQTT** | `1883` | Pi 5 / Laptop | Cả hai | Topic `robot/audio/status`: Đồng bộ trạng thái speaking/idle |
| **MQTT** | `1883` | Pi 5 (`Computer_vision_1`) | Laptop (`AI ADAM`) | Topic `robot/vision/detections`: Tọa độ mặt & cảm xúc |
| **HTTP** | `8008` | Laptop (`camera_server.py`) | Trình duyệt / Tablet | API chia sẻ trạng thái Avatar, âm thanh và chuyển động |
| **HTTP** | `8501` | Laptop (`app.py`) | Trình duyệt Web | Giao diện tương tác người dùng Streamlit (Chế độ Debug) |
| **HTTP** | `11434` | Laptop Localhost | Ollama Service | Cổng API suy luận LLM & Embeddings |

### 📝 Định dạng Gói tin WebSocket (Port 8765):
```json
// 1. Backend -> Tablet: Đổi biểu cảm khuôn mặt
{"type": "emotion", "value": "HAPPY"} // THINKING, NORMAL, BIG_SMILE, ANGRY,...

// 2. Backend -> Tablet: Đồng bộ cử động môi theo giọng đọc
{"type": "speaking", "value": true} // true khi loa phát, false khi dừng

// 3. Backend -> Tablet: Hiển thị phụ đề chữ Neon
{
  "type": "subtitle",
  "text": "Dạ xin chào! Em là Adam, Trợ lý ảo của Khoa Công nghệ Cơ khí...",
  "append": false,
  "color": "#00F3FF",
  "typing": true
}

// 4. Tablet -> Backend: Chạm màn hình đánh thức Robot
{"action": "wake_up"}

// 5. Tablet -> Backend: Chạm ngắt lời
{"action": "stop_speaking"}

// 6. Backend -> Tablet: Eye-follow độc lập với biểu cảm robot
{
  "type": "gaze",
  "x": 0.35,
  "y": -0.12,
  "confidence": 0.91,
  "face_detected": true,
  "source_timestamp_ms": 1790590000000,
  "sent_at_ms": 1790590000012
}
```

### 📝 Định dạng Gói tin MQTT `robot/vision/detections`:
```json
{
  "face_detected": true,
  "face_x": 0.12,
  "face_y": -0.05,
  "raw_face_x": 0.14,
  "raw_face_y": -0.08,
  "face_count": 2,
  "gaze_updated": true,
  "captured_at_ms": 1790590000000,
  "emotion": "happy",
  "name": "Khách tham quan"
}
```

---

## 🔄 6. QUY TRÌNH HOẠT ĐỘNG TOÀN DIỆN (END-TO-END LIFECYCLE)

```text
[1. CHẾ ĐỘ CHỜ (IDLE/WAITING)]
  ├── Avatar ở trạng thái nghỉ ngơi, mắt chớp tự nhiên mỗi 4 giây.
  ├── Camera quét tìm khuôn mặt người đứng trước robot.
  └── Micro INMP441 lắng nghe liên tục trong nền.
          │
          ▼
[2. KÍCH HOẠT ĐÁNH THỨC (WAKE WORD ACTIVATION)]
  ├── Người dùng nói: "Chào Adam", "Adam ơi", "Hey Adam", "Xin chào"...
  ├── Module Voice Listener phát hiện từ khóa đánh thức.
  ├── Hệ thống chuyển sang trạng thái Active (Thức giấc).
  ├── Avatar mở to mắt, hướng ánh nhìn về phía mặt người dùng (Face Tracking).
  └── Phát lời chào: "Dạ, Adam nghe đây ạ! Em có thể giúp gì cho anh/chị hôm nay ạ?"
          │
          ▼
[3. TIẾP NHẬN CÂU HỎI (LISTENING & SPEECH-TO-TEXT)]
  ├── Người dùng đặt câu hỏi (Ví dụ: "Ngành Cơ điện tử học những gì?").
  ├── Micro INMP441 thu âm -> Lọc nhiễu SoX -> Cắt VAD -> Đẩy lên MQTT.
  ├── Laptop nhận gói âm thanh -> SpeechRecognition nhận diện tiếng Việt.
  └── ASR Normalizer tự động hiệu đính các từ chuyên ngành Cơ khí/IUH.
          │
          ▼
[4. TƯ DUY & TRUY XUẤT TRI THỨC (THINKING & RAG INFERENCE)]
  ├── Avatar chuyển trạng thái "Suy nghĩ" (Thinking animation).
  ├── Embed câu hỏi qua `mxbai-embed-large` -> Tìm kiếm trong ChromaDB (Top K=4).
  ├── Lấy cảm xúc hiện tại từ Camera (Vui vẻ, Buồn, Bình thường...).
  ├── Ghép Prompt ngữ cảnh + Yêu cầu Zero-Hallucination + Cảm xúc.
  └── LLM `qwen2.5:3b` sinh câu trả lời súc tích (1-2 câu ngắn).
          │
          ▼
[5. PHẢN HỒI & TỔNG HỢP ÂM THANH (SPEAKING & TTS STREAM)]
  ├── Text câu trả lời được đưa qua TTS Engine sinh giọng nói tiếng Việt.
  ├── Gói âm thanh được gửi qua MQTT `robot/audio/output` xuống Loa Pi 5.
  ├── Đồng thời cập nhật trạng thái `speaking = True` lên Avatar Server.
  └── Avatar mấp máy khẩu hình miệng và hiển thị phụ đề trực quan trên màn hình.
          │
          ▼
[6. TIẾP TỤC ĐỐI THOẠI HOẶC TỰ ĐỘNG VỀ CHẾ ĐỘ CHỜ (SESSION TIMEOUT)]
  ├── Nếu người dùng nói "Cảm ơn", "Tạm biệt" -> Adam chào tạm biệt và về chế độ chờ.
  └── Nếu quá `SESSION_IDLE_TIMEOUT` (mặc định 30 giây), không có mặt và robot không bận -> xóa phiên rồi về chế độ chờ.
```

---

## ⚙ 7. HƯỚNG DẪN CÀI ĐẶT & CHUẨN BỊ MÔI TRƯỜNG

### A. Chuẩn bị trên Raspberry Pi 5 (Phần cứng)
1. **Cài đặt các gói hệ thống qua APT**:
   ```bash
   sudo apt update
   sudo apt install -y mosquitto mosquitto-clients python3-pip python3-pyaudio \
                       python3-numpy python3-paho-mqtt sox libsox-fmt-all \
                       portaudio19-dev alsa-utils libgl1-mesa-glx
   ```
2. **Khai báo I2S trong `/boot/firmware/config.txt`**:
   ```ini
   dtoverlay=max98357a
   dtparam=i2s=on
   dtoverlay=i2s-mic
   dtoverlay=googlevoicehat-soundcard
   dtparam=audio=on
   ```
   *(Khởi động lại Pi 5 sau khi sửa: `sudo reboot`)*.

3. **Cài đặt môi trường Python cho Audio & Vision**:
   ```bash
   # Cài đặt cho Audio Service
   cd ~/robot_service/Audio_service
   python3 -m venv --system-site-packages .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   python setup_alsa.py  # Cấu hình ALSA 5-Layer

   # Cài đặt cho Camera Vision
   cd ~/robot_service/Computer_vision_1
   python3 -m venv --system-site-packages .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

### B. Chuẩn bị trên Laptop / AI Server
1. **Cài đặt Ollama & Kéo Models**:
   - Tải và cài đặt Ollama từ trang chủ: [ollama.com](https://ollama.com)
   - Mở Terminal/CMD và tải 2 model cần thiết:
     ```bash
     ollama pull qwen2.5:3b
     ollama pull mxbai-embed-large
     ```
2. **Cài đặt thư viện Python cho AI ADAM**:
   ```powershell
   cd "d:\robot_service\AI ADAM"
   python -m venv venv
   .\venv\Scripts\activate
   pip install -r requirements.txt
   ```

---

## 🚀 8. QUY TRÌNH KHỞI CHẠY & VẬN HÀNH HỆ THỐNG

### BƯỚC 1: Khởi động Dịch vụ trên Raspberry Pi 5
1. **Kiểm tra IP của Raspberry Pi 5**:
   ```bash
   hostname -I
   # Ví dụ: 192.168.1.114
   ```
2. **Khởi động MQTT Mosquitto**:
   ```bash
   sudo systemctl start mosquitto
   ```
3. **Chạy Dịch vụ Âm thanh (Terminal 1)**:
   ```bash
   cd ~/robot_service/Audio_service
   source .venv/bin/activate
   python main.py
   ```
4. **Chạy Dịch vụ Camera Cảm xúc (Terminal 2)**:
   ```bash
cd /home/pi5/Computer_vision_1
.venv/bin/python3 emotion_detection.py
   ```

---

### BƯỚC 2: Cấu hình và Khởi động Bộ não AI Server trên Laptop
1. **Cập nhật IP của Pi 5 vào cấu hình**:
   Mở file `d:\robot_service\AI ADAM\src\config.py` và sửa:
   ```python
   MQTT_BROKER_IP = "192.168.1.114"  # Điền đúng IP của Pi 5
   ```
2. **Kiểm tra model Ollama (chỉ cần thực hiện khi cài đặt lần đầu)**:
   ```powershell
   ollama list
   ```
   Danh sách cần có `qwen2.5:3b` và `mxbai-embed-large`. Nếu thiếu, chạy:
   ```powershell
   ollama pull qwen2.5:3b
   ollama pull mxbai-embed-large
   ```

3. **Khởi chạy Bộ não AI (chọn 1 trong 2 chế độ)**:

   * **👉 CHẾ ĐỘ 1: Chạy app**:
     ```powershell
     cd "D:\robot_service\AI ADAM"
     python robot_backend.py
     ```
     Đây là lệnh vận hành chuẩn. `robot_backend.py` sẽ tự động:

     - Chuyển từ lệnh `python` của hệ thống sang Python 3.12 trong `AI ADAM\venv`.
     - Kiểm tra cổng Ollama `11434`; nếu Ollama chưa chạy thì tự khởi động `ollama serve` và chờ dịch vụ sẵn sàng.
     - Nạp Qwen local, bộ định tuyến DeepSeek API, RAG và cơ sở tri thức.
     - Khởi động WebSocket Tablet `8765`, Avatar HTTP `8008`, nhận dạng giọng nói và kết nối MQTT tới Pi.

     Không cần kích hoạt `venv` và không cần mở một cửa sổ riêng để chạy `ollama serve`. Khi xuất hiện dòng dưới đây, backend Laptop đã khởi động xong:
     ```text
     [AI ADAM] ✅ TẤT CẢ DỊCH VỤ ĐÃ HOẠT ĐỘNG THÀNH CÔNG!
     ```
     Nếu MQTT báo `timed out`, backend Laptop vẫn hoạt động nhưng Pi hoặc Mosquitto tại địa chỉ cấu hình chưa sẵn sàng.

4. **Dừng hệ thống khi chạy trực tiếp trong PowerShell**:

   Nhấn `Ctrl+C` tại cửa sổ đang chạy `robot_backend.py`. Backend sẽ dừng các dịch vụ con. Ollama do backend tự khởi động có thể tiếp tục chạy để phục vụ lần khởi động sau; nếu muốn dừng Ollama hoàn toàn, chạy:
   ```powershell
   Stop-Process -Name "ollama" -Force -ErrorAction SilentlyContinue
   ```

5. **Kiểm tra trạng thái các cổng trên Laptop**:
   ```powershell
   Test-NetConnection 127.0.0.1 -Port 11434  # Ollama
   Test-NetConnection 127.0.0.1 -Port 8008   # Avatar HTTP
   Test-NetConnection 127.0.0.1 -Port 8765   # WebSocket Tablet
   ```
   Giá trị `TcpTestSucceeded : True` nghĩa là dịch vụ tương ứng đang hoạt động.

6. **Vị trí log tập trung**:
   ```text
   D:\robot_service\log
   ```
   Xem log backend theo thời gian thực:
   ```powershell
   Get-Content "D:\robot_service\log\backend_stdout.log" -Wait -Tail 30
   ```
   Xem log hội thoại và Wake Word:
   ```powershell
   Get-Content "D:\robot_service\log\voice_listener.log" -Wait -Tail 30
   ```

---

### BƯỚC 3: Kết nối & Vận hành Giao diện Tablet Android (`Adam_face_tablet`)

#### 1. Thiết lập Cáp USB vật lý (USB Tethering)
1. Cắm cáp USB Type-C giữa Tablet và Raspberry Pi 5 (hoặc cắm vào Laptop/PC).
2. Trên Tablet Android:
   - Vào **Cài đặt (Settings)** $\rightarrow$ **Mạng & Internet (Network & Internet)**.
   - Chọn **Điểm phát sóng & chia sẻ kết nối (Hotspot & Tethering)**.
   - Bật công tắc **Chia sẻ kết nối qua USB (USB Tethering)**.
3. Địa chỉ IP mặc định của mạng USB Tethering thường là:
   - `192.168.42.129` (IP của Tablet gán cho Host) hoặc `192.168.42.1`.
   *(Mẹo: Nếu cắm cáp trực tiếp vào Laptop và có cài đặt ADB, bạn chỉ cần gõ: `adb reverse tcp:8765 tcp:8765` là Tablet có thể kết nối ngay qua `127.0.0.1:8765`)*.

#### 2. Khởi chạy ứng dụng Flutter trên Tablet
```powershell
cd "d:\robot_service\Adam_face_tablet\apptest"
flutter run -d <tên_thiết_bị_tablet>
```

#### 3. Cấu hình nhanh IP kết nối trực tiếp trên màn hình Tablet
1. Quan sát góc trên bên phải màn hình Tablet: Huy hiệu hiển thị chấm đỏ nhấp nháy **"Mất kết nối"**.
2. **Chạm vào huy hiệu** để mở hộp thoại **"Cấu hình IP AI ADAM"**.
3. Bấm vào nút chọn nhanh có sẵn:
   - `192.168.42.129:8765 (USB Tethering Pi)`
   - `127.0.0.1:8765 (ADB Reverse)`
   - Hoặc nhập IP LAN máy chủ AI (ví dụ `192.168.1.50:8765`).
4. Bấm **"Kết nối ngay"**:
   - Chấm chuyển sang **Màu Xanh lá ("AI ADAM Online")**.
   - Phụ đề chữ Neon xuất hiện phía dưới cằm Robot: *"Dạ xin chào! Em là Adam, Trợ lý ảo Khoa Công nghệ Cơ khí IUH."*

#### 4. Trải nghiệm tương tác với Robot
* **Cách 1: Giọng nói**: Đứng trước camera và nói *"Adam ơi"* hoặc *"Chào bạn"*.
* **Cách 2: Cảm ứng chạm**: Chạm nhẹ vào bất kỳ vị trí nào trên khuôn mặt Robot để đánh thức.
* Khi hỏi câu hỏi về phòng ban / tuyển sinh:
  - Mặt Robot chuyển sang **THINKING** (Đang suy nghĩ) và phụ đề hiện con trỏ nhấp nháy `▌`.
  - Loa phát âm thanh câu trả lời $\rightarrow$ Môi Robot mấp máy theo nhịp nói $\rightarrow$ Phụ đề chữ xanh Cyan phát sáng chạy mượt mà từng từ theo giọng nói.

---

## 🛠 9. GIÁM SÁT THỜI GIAN THỰC & XỬ LÝ SỰ CỐ

### 🖥 Công cụ Giám sát Hội thoại (Monitor CLI)
Mở một cửa sổ PowerShell riêng tại Laptop và chạy:
```powershell
Get-Content "D:\robot_service\log\voice_listener.log" -Wait -Tail 30
```
* 🟨 **Màu Vàng**: Bắt được từ khóa đánh thức (Wake Word).
* 🟦 **Màu Xanh Cyan**: Câu nói người dùng vừa được nhận diện (STT).
* 🟩 **Màu Xanh Lá**: Phản hồi thông minh của Robot AI (LLM output).
* 🟪 **Màu Tím**: Kết thúc phiên hoặc quay về trạng thái chờ.

### ❓ Bảng Xử lý Sự cố Nhanh

| Hiện tượng | Nguyên nhân có thể | Cách khắc phục |
| :--- | :--- | :--- |
| **Tablet báo "Mất kết nối" (Chấm đỏ)** | 1. Chưa bật USB Tethering trên Tablet.<br>2. `robot_backend.py` chưa chạy.<br>3. Sai IP Server. | - Vào Cài đặt Android bật lại **USB Tethering**.<br>- Kiểm tra cửa sổ console `robot_backend.py` xem đã hiện dòng `[WS Server] -> Đã sẵn sàng kết nối` chưa.<br>- Chạm vào huy hiệu ở góc màn hình Tablet chọn lại IP `192.168.42.129:8765` hoặc `127.0.0.1:8765`. |
| **Nói "Chào Adam" nhưng robot không phản hồi** | 1. Pi/backend/MQTT mất kết nối.<br>2. Mic/VAD không bắt câu.<br>3. STT/wake word chưa nhận đúng. | - Kiểm tra Pi `192.168.1.121`, `systemctl is-active audio-service mosquitto` và `journalctl -u audio-service -b --no-pager`.<br>- So WAV giọng người với mốc mic ổn định tại mục 4.2 trước khi đổi gain.<br>- Nếu WAV vẫn tốt, kiểm log STT/backend; không tăng **Mic Boost** theo suy đoán. |
| **Nhận diện được câu hỏi nhưng robot không nói** | 1. Ollama khởi động lỗi.<br>2. Chưa tải model `qwen2.5:3b`.<br>3. Mất kết nối Loa MAX98357A. | - Xem `D:\robot_service\log\ollama_stderr.log` và chạy `ollama list` để kiểm tra model.<br>- Chạy lệnh test loa trên Pi: `python test_mic_record.py`. |
| **Avatar không liếc mắt theo khuôn mặt** | 1. `emotion_detection.py` chưa chạy.<br>2. Chưa cắm chắc cáp Camera CSI. | - Kiểm tra camera trên Pi: `rpicam-hello`.<br>- Xem log `emotion_detection.py` xem có nhận diện được mặt không. |
| **Bị xung đột tiến trình cổng hoặc crash nền** | Một phiên `robot_backend.py` cũ vẫn chiếm cổng 8008 hoặc 8765. | Quay lại cửa sổ backend cũ và nhấn `Ctrl+C`. Không dùng `Stop-Process -Name python` vì có thể dừng nhầm chương trình Python khác. |

---

## 👨‍💻 THÔNG TIN ĐỒNG HÀNH & PHÁT TRIỂN

* **Đơn vị phát triển**: Khoa Công nghệ Cơ khí – Trường Đại học Công nghiệp TP.HCM (IUH).
* **Ứng dụng**: Trợ lý đón tiếp, tư vấn tuyển sinh tại sảnh tòa nhà X và các sự kiện triển lãm khoa học công nghệ.
* **Liên hệ hỗ trợ**: Văn phòng Khoa Công nghệ Cơ khí, Lầu 3 Nhà X, Đại học Công nghiệp TP.HCM.
