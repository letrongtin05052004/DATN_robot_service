import os

try:
    from dotenv import load_dotenv

    _CONFIG_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
    _CONFIG_BASE_DIR = os.path.dirname(_CONFIG_SRC_DIR)
    load_dotenv(os.path.join(_CONFIG_BASE_DIR, ".env"), override=False)
except ImportError:
    # Tự động nạp .env nếu thư viện python-dotenv chưa cài đặt trên môi trường hệ thống
    _CONFIG_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
    _CONFIG_BASE_DIR = os.path.dirname(_CONFIG_SRC_DIR)
    _env_file = os.path.join(_CONFIG_BASE_DIR, ".env")
    if os.path.exists(_env_file):
        try:
            with open(_env_file, "r", encoding="utf-8") as _f:
                for _line in _f:
                    _line = _line.strip()
                    if _line and not _line.startswith("#") and "=" in _line:
                        _k, _v = _line.split("=", 1)
                        _k = _k.strip()
                        if _k not in os.environ:
                            os.environ[_k] = _v.strip().strip("'\"")
        except Exception:
            pass


def _env_bool(name, default=False):
    """Đọc biến môi trường boolean theo cách an toàn và nhất quán."""
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    return raw_value.strip().lower() in {"1", "true", "yes", "on"}


# Mô hình Ollama local - tuyến mặc định, vẫn hoạt động khi mất Internet.
LLM_MODEL = os.getenv("LOCAL_LLM_MODEL", "qwen2.5:3b")
LOCAL_LLM_NUM_PREDICT = int(os.getenv("LOCAL_LLM_NUM_PREDICT", "180"))
LOCAL_LLM_NUM_CTX = int(os.getenv("LOCAL_LLM_NUM_CTX", "4096"))

# DeepSeek API - tuyến cloud tùy chọn. Không ghi API key trực tiếp vào source code.
DEEPSEEK_ENABLED = _env_bool("DEEPSEEK_ENABLED", False)
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "").strip()
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
DEEPSEEK_TIMEOUT_SECONDS = float(os.getenv("DEEPSEEK_TIMEOUT_SECONDS", "12"))
DEEPSEEK_MAX_TOKENS = int(os.getenv("DEEPSEEK_MAX_TOKENS", "220"))

# local_first: chỉ dùng cloud cho câu hỏi phức tạp; cloud_first: ưu tiên cloud;
# local_only: vô hiệu hóa cloud dù có API key.
LLM_ROUTING_MODE = os.getenv("LLM_ROUTING_MODE", "local_first").strip().lower()
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "mxbai-embed-large")

# Đường dẫn tệp và thư mục
SRC_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(SRC_DIR)
DATA_DIR = os.path.join(BASE_DIR, "data")


def get_sqlite_db_path() -> str:
    """Trả về đường dẫn tuyệt đối của CSDL SQLite, ưu tiên biến môi trường SQLITE_DB_PATH."""
    env_path = os.getenv("SQLITE_DB_PATH")
    if env_path and env_path.strip():
        return os.path.abspath(env_path.strip())
    return os.path.abspath(os.path.join(DATA_DIR, "khoa_co_khi.db"))


SQLITE_DB_PATH = get_sqlite_db_path()
CSV_PATH = os.path.join(DATA_DIR, "mechanical_admission_data.csv")
HASH_PATH = os.path.join(DATA_DIR, "db_hash.txt")
VECTOR_DB_DIR = os.path.join(BASE_DIR, "vector_db", "chroma_db")

# Cấu hình Retriever
RETRIEVER_K = 4
RETRIEVAL_RELEVANCE_THRESHOLD = float(os.getenv("RETRIEVAL_RELEVANCE_THRESHOLD", "0.20"))
GROUNDING_MIN_TOKEN_OVERLAP = float(os.getenv("GROUNDING_MIN_TOKEN_OVERLAP", "0.16"))
# Khoảng 3 ký tự/token tiếng Việt; chừa chỗ cho system prompt, câu hỏi và output.
RETRIEVAL_CONTEXT_MAX_CHARS = int(os.getenv(
    "RETRIEVAL_CONTEXT_MAX_CHARS",
    str(max(1800, min(7000, LOCAL_LLM_NUM_CTX * 3 - 1800))),
))

# Các timeout có mục đích riêng, không dùng chung một giá trị cho cả lượt nói và phiên.
TURN_SILENCE_TIMEOUT = float(os.getenv("TURN_SILENCE_TIMEOUT", "3"))
FACE_TIMEOUT = float(os.getenv("FACE_TIMEOUT", "15"))
SESSION_IDLE_TIMEOUT = float(os.getenv("SESSION_IDLE_TIMEOUT", "45"))
SESSION_MAX_TURNS = int(os.getenv("SESSION_MAX_TURNS", "6"))

# Alias tương thích với Voice Listener cũ.
IDLE_TIMEOUT = SESSION_IDLE_TIMEOUT

# Cấu hình MQTT Broker (Chạy trên Raspberry Pi 5)
# Mặc định là localhost (127.0.0.1). Khi chạy thực tế trên robot,
# hãy đổi địa chỉ IP này thành IP của Raspberry Pi 5.
MQTT_BROKER_IP = os.getenv("MQTT_BROKER_IP", "192.168.1.121")
MQTT_PORT = 1883
MQTT_TOPIC = "robot/vision/detections"

# Cấu hình MQTT Topics cho Âm thanh (Micro INMP441 & Loa MAX98375A trên Pi 5)
MQTT_AUDIO_INPUT_TOPIC = "robot/audio/input"      # Laptop nhận dữ liệu thu âm từ Pi 5
MQTT_AUDIO_OUTPUT_TOPIC = "robot/audio/output"    # Laptop gửi giọng nói TTS xuống Loa Pi 5
MQTT_AUDIO_STATUS_TOPIC = "robot/audio/status"    # Đồng bộ trạng thái phát âm thanh giữa 2 thiết bị
MQTT_AUDIO_ACK_TOPIC = "robot/audio/ack"          # Pi 5 gửi ACK queued/played/failed lên Laptop
MQTT_AUDIO_BARGE_IN_TOPIC = os.getenv("MQTT_AUDIO_BARGE_IN_TOPIC", "robot/audio/barge_in")
MQTT_AUDIO_PLAYBACK_TIMEOUT = float(os.getenv("MQTT_AUDIO_PLAYBACK_TIMEOUT", "20.0"))

# Cấu hình MQTT Topics & Tham số Tự hành Dẫn đường (ROS 2 Nav2 <-> AI ADAM <-> Pi 5 IMX500)
MQTT_NAV_GOAL_TOPIC = os.getenv("MQTT_NAV_GOAL_TOPIC", "robot/navigation/goal")
MQTT_NAV_CANCEL_TOPIC = os.getenv("MQTT_NAV_CANCEL_TOPIC", "robot/navigation/cancel")
MQTT_NAV_STATUS_TOPIC = os.getenv("MQTT_NAV_STATUS_TOPIC", "robot/navigation/status")
MQTT_NAV_MOVING_TOPIC = os.getenv("MQTT_NAV_MOVING_TOPIC", "robot/navigation/moving")
MQTT_VISION_PIN_TOPIC = os.getenv("MQTT_VISION_PIN_TOPIC", "robot/vision/identity/pin")
MQTT_VISION_PIN_STATUS_TOPIC = os.getenv(
    "MQTT_VISION_PIN_STATUS_TOPIC", "robot/vision/identity/pin_status"
)
NAV_REACQUIRE_TIMEOUT = float(os.getenv("NAV_REACQUIRE_TIMEOUT", "45.0"))
NAV_QUEUE_MAX_SIZE = int(os.getenv("NAV_QUEUE_MAX_SIZE", "5"))
NAV_ACK_TTS_COOLDOWN = float(os.getenv("NAV_ACK_TTS_COOLDOWN", "3.0"))

# Cấu hình kiểm tra khuôn mặt khi thức dậy (Wake up)
REQUIRE_FACE_FOR_WAKEUP = False

# Cấu hình Task H: Kho kiến thức có kiểm duyệt & Safe Crawler
CRAWLER_MAX_HOPS = int(os.getenv("CRAWLER_MAX_HOPS", "5"))
CRAWLER_TIMEOUT_SECONDS = float(os.getenv("CRAWLER_TIMEOUT_SECONDS", "10"))
CRAWLER_MAX_BYTES = int(os.getenv("CRAWLER_MAX_BYTES", str(10 * 1024 * 1024)))
CRAWLER_USER_AGENT = os.getenv("CRAWLER_USER_AGENT", "ADAM-Knowledge-Bot/1.0 (+http://iuh.edu.vn)")
ALLOWED_MIME_TYPES = (
    "text/html",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "text/plain",
    "text/markdown",
)
KNOWLEDGE_CHUNK_SIZE = int(os.getenv("KNOWLEDGE_CHUNK_SIZE", "800"))
KNOWLEDGE_CHUNK_OVERLAP = int(os.getenv("KNOWLEDGE_CHUNK_OVERLAP", "120"))
DEFAULT_RECHECK_INTERVAL_DAYS = int(os.getenv("DEFAULT_RECHECK_INTERVAL_DAYS", "30"))
SEEDS_DIR = os.path.join(DATA_DIR, "seeds")

