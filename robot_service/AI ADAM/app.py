import streamlit as st
import os
import sys
import time
import speech_recognition as sr
from io import BytesIO
import re
import queue
import threading
# Thêm đường dẫn thư mục gốc vào python path để import src
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src.assistant import AdmissionAssistant
from src import config
from src.tts_stream import download_tts

# Cấu hình khởi động Camera Server
@st.cache_resource
def start_camera_server():
    try:
        from src import camera_server
        camera_server.start(port=8008)
        return camera_server
    except Exception as e:
        safe_err = str(e).encode('ascii', errors='ignore').decode('ascii')
        print(f"Error starting camera server: {safe_err}")
        return None

avatar_server = start_camera_server()

# Khởi chạy luồng nghe giọng nói Wake Word trong nền
@st.cache_resource
def start_wake_word_listener():
    try:
        from src.voice_listener import WakeWordListener
        listener = WakeWordListener()
        listener.start()
        return listener
    except Exception as e:
        print(f"Error starting wake word listener: {e}")
        return None

wake_listener = start_wake_word_listener()
if wake_listener is not None and not wake_listener.running:
    wake_listener.start()

def get_active_microphone():
    try:
        mics = sr.Microphone.list_microphone_names()
        preferred_keywords = ["microphone array", "mic input", "realtek hd audio mic"]
        for kw in preferred_keywords:
            for idx, name in enumerate(mics):
                name_lower = name.lower()
                if kw in name_lower and "stereo mix" not in name_lower and "virtual" not in name_lower:
                    safe_name = name.encode('ascii', errors='ignore').decode('ascii')
                    print(f"Selected Mic: Index {idx} - {safe_name}")
                    return sr.Microphone(device_index=idx)
    except Exception as e:
        safe_err = str(e).encode('ascii', errors='ignore').decode('ascii')
        print(f"Error finding Mic: {safe_err}")
    return sr.Microphone()

# Cấu hình trang Streamlit
st.set_page_config(
    page_title="Tư vấn Tuyển sinh Khoa Công nghệ Cơ khí - IUH",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# Luôn kích hoạt loa tự động
st.session_state.tts_enabled = True

# Khởi tạo page state và tự động reset trạng thái toàn cục khi tải lại trang (Session mới)
if "session_initialized" not in st.session_state:
    st.session_state.session_initialized = True
    st.session_state.page = "interaction"
    st.session_state.messages = [
        {"role": "assistant", "content": "Dạ xin chào! Em là Adam, Robot dịch vụ của Khoa Công nghệ Cơ khí IUH. Em có thể giúp gì cho anh/chị hôm nay ạ?"}
    ]
    if avatar_server is not None:
        avatar_server.clear_audio_queue()
        avatar_server.clear_audio_input_queue()
        with avatar_server.STATE_LOCK:
            avatar_server.STATE["smiling"] = False
            avatar_server.STATE["thinking"] = False
            avatar_server.STATE["speaking"] = False
            avatar_server.STATE["voice_query"] = ""
            avatar_server.STATE["active_page"] = "interaction"
            avatar_server.STATE["conversation_active"] = False  # Bắt đầu ở chế độ chờ (Waiting Mode)
            avatar_server.STATE["speaking_start_time"] = 0.0


# Áp dụng Custom CSS cho toàn bộ ứng dụng và chuyển tiếp mượt mà
st.markdown("""
<style>
    /* Hiệu ứng chuyển trang mượt mà */
    .main .block-container {
        animation: fadeIn 0.8s ease-in-out forwards;
    }
    @keyframes fadeIn {
        from { opacity: 0; transform: translateY(10px); }
        to { opacity: 1; transform: translateY(0); }
    }

    /* Ẩn hoàn toàn sidebar và header streamlit */
    [data-testid="stSidebar"] {
        display: none !important;
    }
    [data-testid="stHeader"] {
        display: none !important;
    }
    footer {
        display: none !important;
    }
    
    .stApp, [data-testid="stAppViewContainer"], [data-testid="stMainViewContainer"], .main {
        background-color: #090d16 !important;
        background: #090d16 !important;
        color: #f8fafc !important;
    }
    
    /* Thiết kế Banner Trang 1 */
    .banner-container {
        background: linear-gradient(135deg, #003F88 0%, #0056B3 50%, #FF6F00 100%);
        color: white;
        padding: 2rem;
        border-radius: 16px;
        margin-bottom: 2rem;
        box-shadow: 0 10px 30px rgba(0,0,0,0.15);
        text-align: center;
        position: relative;
        overflow: hidden;
    }
    .banner-title {
        font-size: 2.2rem;
        font-weight: 800;
        margin-bottom: 0.5rem;
        text-transform: uppercase;
        letter-spacing: 1px;
        text-shadow: 2px 2px 4px rgba(0,0,0,0.3);
        font-family: 'Inter', sans-serif;
    }
    .banner-subtitle {
        font-size: 1.1rem;
        font-weight: 400;
        opacity: 0.9;
        font-style: italic;
    }
    
    /* Hộp liên hệ */
    .contact-box {
        background-color: rgba(15, 23, 42, 0.4);
        border-left: 4px solid #00F3FF;
        padding: 1rem;
        border-radius: 8px;
        margin-top: 1rem;
        font-size: 0.9rem;
        color: #e2e8f0;
    }
    .contact-box a {
        color: #00F3FF !important;
        text-decoration: none;
    }
    
    .settings-card-title {
        color: #00F3FF;
        font-weight: 700;
        font-size: 1.25rem;
        border-bottom: 2px solid #FF6F00;
        padding-bottom: 0.4rem;
        margin-top: 1.5rem;
        margin-bottom: 0.8rem;
    }
    
    /* Hiệu ứng nút Rebuild CSDL phát sáng cam */
    #rebuild-btn-marker ~ div button {
        background: linear-gradient(135deg, #FF6F00 0%, #FF9E00 100%) !important;
        color: white !important;
        border: none !important;
        box-shadow: 0 0 15px rgba(255, 111, 0, 0.4) !important;
        animation: glow-orange 1.5s infinite alternate !important;
        font-weight: 700 !important;
        transition: all 0.3s ease !important;
    }
    #rebuild-btn-marker ~ div button:hover {
        transform: scale(1.02);
        box-shadow: 0 0 25px rgba(255, 111, 0, 0.8) !important;
    }
    @keyframes glow-orange {
        0% { box-shadow: 0 0 10px rgba(255, 111, 0, 0.4); }
        100% { box-shadow: 0 0 25px rgba(255, 111, 0, 0.8); }
    }
    
    /* Hiệu ứng nút Bắt đầu tư vấn lớn phát sáng xanh cyan */
    #start-btn-marker ~ div button {
        background: linear-gradient(135deg, #00F3FF 0%, #0088FF 100%) !important;
        color: #0f172a !important;
        font-size: 1.6rem !important;
        font-weight: 800 !important;
        padding: 1.2rem 2.5rem !important;
        border-radius: 50px !important;
        border: none !important;
        box-shadow: 0 0 25px rgba(0, 243, 255, 0.5) !important;
        animation: glow-cyan 2s infinite alternate !important;
        transition: all 0.3s ease !important;
        margin: 0 auto !important;
        display: block !important;
    }
    #start-btn-marker ~ div button:hover {
        transform: scale(1.05);
        box-shadow: 0 0 40px rgba(0, 243, 255, 0.9) !important;
    }
    @keyframes glow-cyan {
        0% { box-shadow: 0 0 15px rgba(0, 243, 255, 0.4); }
        100% { box-shadow: 0 0 35px rgba(0, 243, 255, 0.9); }
    }
    
    /* Hiệu ứng nút Micro phát sáng xanh cyan ở tâm Trang 2 */
    #mic-btn-marker ~ div button {
        background: linear-gradient(135deg, #00F3FF 0%, #0088FF 100%) !important;
        color: #0f172a !important;
        font-size: 1.2rem !important;
        font-weight: 800 !important;
        padding: 0.8rem 1.5rem !important;
        border-radius: 30px !important;
        border: none !important;
        box-shadow: 0 0 15px rgba(0, 243, 255, 0.4) !important;
        animation: glow-mic 2s infinite alternate !important;
        transition: all 0.3s ease !important;
    }
    #mic-btn-marker ~ div button:hover {
        transform: scale(1.05);
        box-shadow: 0 0 30px rgba(0, 243, 255, 0.8) !important;
    }
    @keyframes glow-mic {
        0% { box-shadow: 0 0 10px rgba(0, 243, 255, 0.4); }
        100% { box-shadow: 0 0 25px rgba(0, 243, 255, 0.8); }
    }
</style>
""", unsafe_allow_html=True)

# Khởi tạo instance của AdmissionAssistant
@st.cache_resource(show_spinner=False)
def load_assistant(force_rebuild=False):
    return AdmissionAssistant(force_rebuild=force_rebuild)

if "assistant" not in st.session_state:
    with st.spinner("🤖 Đang khởi động bộ não AI tuyển sinh..."):
        try:
            st.session_state.assistant = load_assistant()
        except Exception as e:
            st.error(f"❌ Không thể khởi động AI: {e}")
            st.stop()

# ==============================================================================
# GIAO DIỆN TƯƠNG TÁC AI (INTERACTION PAGE)
# ==============================================================================
if st.session_state.page == "interaction":
    if avatar_server is not None:
        with avatar_server.STATE_LOCK:
            avatar_server.STATE["active_page"] = "interaction"

    # Hiển thị AI Face tối giản ở trung tâm
    st.markdown("<br>", unsafe_allow_html=True)
    col_face_l, col_face_c, col_face_r = st.columns([1, 2, 1])
    with col_face_c:
        if avatar_server is not None:
            import streamlit.components.v1 as components
            from src.avatar_html import get_avatar_html
            # Chạy chế độ minimalist=True (không viền tròn, không nền)
            avatar_html_code = get_avatar_html(port=8008, minimalist=True)
            components.html(avatar_html_code, height=450, scrolling=False)
            
    # Placeholder hiển thị Phụ đề lớn
    st.markdown("<br>", unsafe_allow_html=True)
    subtitle_placeholder = st.empty()
    
    def speak_error(message, color=None):
        try:
            if avatar_server is not None:
                avatar_server.clear_audio_queue()
            audio_bytes = download_tts(message)
            if audio_bytes:
                if avatar_server is not None:
                    avatar_server.set_speaking(True)
                    avatar_server.set_thinking(False)
                    try:
                        avatar_server.publish_audio_to_pi(audio_bytes)
                    except Exception as mqtt_snd_err:
                        print(f"Lỗi gửi âm thanh MQTT in speak_error: {mqtt_snd_err}")
                time.sleep(len(audio_bytes) / 6500.0 if audio_bytes else 1.5)
            
            # Tự động chọn màu sắc dựa trên trạng thái hội thoại hoạt động
            if color is None:
                is_active = False
                if avatar_server is not None:
                    with avatar_server.STATE_LOCK:
                        is_active = avatar_server.STATE.get("conversation_active", False)
                sub_color = "#00F3FF" if is_active else "#FFA500"
                shadow_color = "rgba(0, 243, 255, 0.5)" if is_active else "rgba(255, 165, 0, 0.5)"
            else:
                sub_color = color
                shadow_color = "rgba(255, 165, 0, 0.5)"
                if color == "#00F3FF":
                    shadow_color = "rgba(0, 243, 255, 0.5)"

            subtitle_placeholder.markdown(
                f'<div style="text-align: center; padding: 5px 40px; margin-top: -25px; min-height: 80px;">'
                f'<div style="font-size: 1.4rem; font-weight: 700; color: {sub_color}; text-shadow: 0 0 10px {shadow_color}; font-family: \'Inter\', sans-serif; line-height: 1.5;">'
                f'{message}'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True
            )
            if avatar_server is not None:
                avatar_server.set_thinking(False)
                avatar_server.set_speaking(False)
        except Exception as speak_err:
            print(f"Error speaking error message: {speak_err}")

    # Lấy câu hỏi được nhận diện tự động từ wake word trước để phục vụ hiển thị phụ đề và trạng thái
    voice_question = st.session_state.pop("voice_question", None)
    question = ""
    cleaned_question = ""
    is_real_question = False
    voice_from_stt = False
    
    if voice_question:
        if voice_question == "__greeting__":
            pass
        elif voice_question not in ["__listen__", "__greeting__"]:
            question = voice_question
            from src.assistant import correct_asr_with_llm, clean_voice_input
            normalized_question = correct_asr_with_llm(question)
            cleaned_question = clean_voice_input(normalized_question)
            is_real_question = True
            voice_from_stt = True

    # Kiểm tra trạng thái hoạt động để hiển thị phụ đề tương ứng
    is_active = False
    if avatar_server is not None:
        with avatar_server.STATE_LOCK:
            is_active = avatar_server.STATE.get("conversation_active", False)
    st.session_state.conversation_active_state = is_active
            
    if is_real_question:
        # Chuyển mặt Adam sang trạng thái suy nghĩ luôn và xóa câu chào
        if avatar_server is not None:
            avatar_server.clear_audio_queue()
            avatar_server.set_thinking(True)
        
        default_sub = f'💬 "{cleaned_question}"'
        sub_color = "#FFFFFF"
        shadow_color = "rgba(255, 255, 255, 0.2)"
    else:
        if is_active:
            default_sub = "Chào mừng bạn đến với IUH! Adam đang lắng nghe, hãy bắt đầu nói chuyện nhé."
            sub_color = "#00F3FF"
            shadow_color = "rgba(0, 243, 255, 0.5)"
        else:
            default_sub = "Adam đang ở chế độ chờ... Hãy nói 'Adam ơi' hoặc 'Xin chào' để bắt đầu trò chuyện nhé."
            sub_color = "#FFA500"
            shadow_color = "rgba(255, 165, 0, 0.5)"

    subtitle_placeholder.markdown(
        f'<div style="text-align: center; padding: 5px 40px; margin-top: -25px; min-height: 80px;">'
        f'<div style="font-size: 1.4rem; font-weight: 700; color: {sub_color}; text-shadow: 0 0 10px {shadow_color}; font-family: \'Inter\', sans-serif; line-height: 1.5;">'
        f'{default_sub}'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True
    )
    
    if voice_question:
        if voice_question == "__greeting__":
            # Tạm dừng listener ngầm để tránh xung đột mic và vọng âm
            if wake_listener is not None:
                wake_listener.stop()
                time.sleep(0.5)
                
            if avatar_server is not None:
                avatar_server.clear_audio_queue()
                avatar_server.clear_audio_input_queue()
                avatar_server.set_thinking(True) # Khóa mic ngầm ngay lập tức bằng trạng thái suy nghĩ
            
            # Lấy thông tin tên từ camera_server.STATE
            user_name = "anh/chị"
            if avatar_server is not None:
                with avatar_server.STATE_LOCK:
                    raw_name = avatar_server.STATE.get("detected_name", "")
                    if raw_name:
                        user_name = raw_name
            
            # Tạo câu chào chỉ chào và giới thiệu bản thân, không đề cập đến cảm xúc
            if user_name and user_name not in ["quý phụ huynh và các bạn học sinh", "Khách", "khách", "anh/chị"]:
                greeting_msg = f"Dạ, em chào {user_name}! Em là Adam, Robot dịch vụ của Khoa Công nghệ Cơ khí IUH. Em có thể giúp gì cho {user_name} hôm nay ạ?"
            else:
                greeting_msg = "Dạ, em chào anh/chị! Em là Adam, Robot dịch vụ của Khoa Công nghệ Cơ khí IUH. Em có thể giúp gì cho anh/chị hôm nay ạ?"
            
            subtitle_placeholder.markdown(
                f'<div style="text-align: center; padding: 5px 40px; margin-top: -25px; min-height: 80px;">'
                f'<div style="font-size: 1.4rem; font-weight: 700; color: #00F3FF; text-shadow: 0 0 10px rgba(0, 243, 255, 0.5); font-family: \'Inter\', sans-serif; line-height: 1.5;">'
                f'🤖 {greeting_msg}'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True
            )
            
            speak_error(greeting_msg)
            st.session_state.messages.append({"role": "assistant", "content": greeting_msg})
            
            # Kích hoạt lại listener ngầm
            if wake_listener is not None:
                wake_listener.start()

    # Xử lý khi có câu hỏi đầu vào
    if question:
        try:
            # Tạm dừng listener ngầm ngay lập tức để tránh thu âm chồng/vọng âm khi đang trả lời
            if wake_listener is not None:
                wake_listener.stop()
                
            # Phân loại câu hỏi qua scope_guard (parity với robot_backend voice path).
            # Không dùng substring goodbye/cam on để bypass scope.
            from src.assistant import normalize_text
            assistant_inst = st.session_state.assistant
            q_norm = normalize_text(cleaned_question)
            scope_result = assistant_inst.scope_guard.classify(cleaned_question)
            scope_allowed = bool(getattr(scope_result, "allowed", False))
            scope_domain = getattr(scope_result, "matched_domain", None)
            is_social_allowed = scope_allowed and scope_domain == "social"
            is_explicit_farewell = bool(assistant_inst._is_real_goodbye(cleaned_question))
            is_goodbye = is_social_allowed and is_explicit_farewell
            
            is_related = (
                is_goodbye
                or is_social_allowed
                or assistant_inst.is_follow_up_question(cleaned_question)
                or assistant_inst.is_question_related(cleaned_question)
            )
            
            if not is_related:
                # Nếu không liên quan, trả về thông báo lỗi chuẩn xác ngay lập tức
                not_found_msg = "Dạ, hiện tại dữ liệu của em chỉ có thông tin về các phòng ban, phòng thí nghiệm, phòng thực hành của Khoa Cơ khí thôi ạ. Anh/Chị có cần em hỗ trợ tìm vị trí phòng nào không ạ?"
                speak_error(not_found_msg)
                
                # Lưu lịch sử trò chuyện
                st.session_state.messages.append({"role": "user", "content": question})
                st.session_state.messages.append({"role": "assistant", "content": not_found_msg})
                
                # Rerun để hiển thị
                st.rerun()
                
            # Đảm bảo phụ đề câu hỏi được hiển thị trong khi xử lý
            subtitle_placeholder.markdown(
                f'<div style="text-align: center; padding: 5px 40px; margin-top: -25px; min-height: 80px;">'
                f'<div style="font-size: 1.3rem; font-weight: 600; color: #FFFFFF; font-family: \'Inter\', sans-serif; line-height: 1.5; opacity: 0.85;">'
                f'💬 "{cleaned_question}"'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True
            )
            
            tts_enabled = st.session_state.get("tts_enabled", True)
            print(f"DEBUG: RAG processing. tts_enabled={tts_enabled}")
            
            # Khởi tạo queue và event
            playback_queue = queue.Queue()
            download_queue = queue.Queue()
            done_event = threading.Event()
            
            # Trích xuất đối tượng assistant ra biến cục bộ
            assistant_inst = st.session_state.assistant
            
            # Luồng Tải TTS Tuần tự để tránh bị Edge TTS chặn giới hạn lưu lượng (rate-limit) do request đồng thời
            def tts_downloader_worker():
                while not done_event.is_set() or not download_queue.empty():
                    try:
                        item = download_queue.get(timeout=0.05)
                        try:
                            audio = download_tts(item["text"])
                            item["audio"] = audio
                        except Exception as download_err:
                            print(f"Error downloading TTS sequentially: {download_err}")
                        finally:
                            item["event"].set()
                    except queue.Empty:
                        time.sleep(0.02)
            
            # Luồng Producer: Lấy token LLM, tách câu và đưa vào các hàng đợi
            def producer_func(assistant, q, tts_active):
                try:
                    sentence_buffer = ""
                    stream_gen = assistant.stream_answer(q, from_stt=voice_from_stt)
                    
                    for chunk in stream_gen:
                        sentence_buffer += chunk
                        
                        # Chuẩn hóa viết tắt tránh ngắt câu sai lệch ở các dấu chấm
                        sentence_buffer = sentence_buffer.replace("TP.HCM", "TP HCM")
                        sentence_buffer = sentence_buffer.replace("Tp.HCM", "TP HCM")
                        sentence_buffer = sentence_buffer.replace("tp.hcm", "tp hcm")
                        sentence_buffer = sentence_buffer.replace("PGS. TS.", "PGS TS")
                        sentence_buffer = sentence_buffer.replace("PGS.TS.", "PGS TS")
                        sentence_buffer = sentence_buffer.replace("PGS.", "PGS")
                        sentence_buffer = sentence_buffer.replace("TS.", "TS")
                        sentence_buffer = sentence_buffer.replace("ThS.", "ThS")
                        sentence_buffer = sentence_buffer.replace("GS.", "GS")
                        # Chuẩn hóa số thứ tự danh sách (ví dụ: "1. Thiết kế" -> "1 Thiết kế") để không bị ngắt câu sai lệch ở dấu chấm sau số
                        sentence_buffer = re.sub(r'\b(\d+)\.\s+(\S)', r'\1 \2', sentence_buffer)
                        
                        # Ẩn phần suy nghĩ nội bộ <think>...</think> của AI
                        while "<think>" in sentence_buffer and "</think>" in sentence_buffer:
                            start = sentence_buffer.find("<think>")
                            end = sentence_buffer.find("</think>") + len("</think>")
                            sentence_buffer = sentence_buffer[:start] + sentence_buffer[end:]
                        # Bỏ qua nếu vẫn đang trong khối <think>
                        if "<think>" in sentence_buffer and "</think>" not in sentence_buffer:
                            continue
                        
                        pattern = r'((?:[^.?!;\n]|\.[a-zA-Z0-9])+(?:\.(?![a-zA-Z0-9])|[?!;\n])+(?=\s))'
                        matches = list(re.finditer(pattern, sentence_buffer))
                        if matches:
                            last_end = 0
                            for m in matches:
                                sentence = m.group(0)
                                
                                # Tránh ngắt câu sai lệch ở các dấu chấm viết tắt hoặc số thứ tự chưa hoàn chỉnh
                                clean_s = sentence.strip()
                                if clean_s.endswith('.'):
                                    if (re.search(r'\b\d+\.$', clean_s) or 
                                        re.search(r'\b(ThS|TS|PGS|GS|TP|Tp|Co|Dr|Prof|vs|ĐH|CĐ|đh|cđ|Th|ts|ths|pgs|gs|tp|cty|Sđt|sđt|PTN|PTH|P)\.$', clean_s, re.IGNORECASE) or
                                        re.search(r'\b[A-Za-z]\.$', clean_s)):
                                        break
                                
                                last_end = m.end()
                                # Chấp nhận tất cả các từ/câu có chứa ít nhất một chữ cái hoặc chữ số để phát đầy đủ âm thanh
                                if sentence.strip() and any(c.isalnum() for c in sentence):
                                    item = {
                                        "text": sentence,
                                        "audio": None,
                                        "event": threading.Event()
                                    }
                                    playback_queue.put(item)
                                    if tts_active:
                                        download_queue.put(item)
                                    else:
                                        item["event"].set()
                            sentence_buffer = sentence_buffer[last_end:]
                            
                    # Dọn dẹp viết tắt nốt cho câu cuối cùng
                    sentence_buffer = sentence_buffer.replace("TP.HCM", "TP HCM")
                    sentence_buffer = sentence_buffer.replace("Tp.HCM", "TP HCM")
                    sentence_buffer = sentence_buffer.replace("tp.hcm", "tp hcm")
                    sentence_buffer = sentence_buffer.replace("PGS. TS.", "PGS TS")
                    sentence_buffer = sentence_buffer.replace("PGS.TS.", "PGS TS")
                    sentence_buffer = sentence_buffer.replace("PGS.", "PGS")
                    sentence_buffer = sentence_buffer.replace("TS.", "TS")
                    sentence_buffer = sentence_buffer.replace("ThS.", "ThS")
                    sentence_buffer = sentence_buffer.replace("GS.", "GS")
                    sentence_buffer = re.sub(r'\b(\d+)\.\s+(\S)', r'\1 \2', sentence_buffer)
                    if sentence_buffer.strip() and any(c.isalnum() for c in sentence_buffer):
                        item = {
                            "text": sentence_buffer,
                            "audio": None,
                            "event": threading.Event()
                        }
                        playback_queue.put(item)
                        if tts_active:
                            download_queue.put(item)
                        else:
                            item["event"].set()
                except Exception as prod_err:
                    print(f"Error in producer thread: {prod_err}")
                    err_msg = "Dạ, hiện tại kết nối đến mô hình AI đang gặp sự cố, anh chị vui lòng kiểm tra dịch vụ Ollama giúp em nhé ạ."
                    item = {
                        "text": err_msg,
                        "audio": None,
                        "event": threading.Event()
                    }
                    playback_queue.put(item)
                    if tts_active:
                        download_queue.put(item)
                    else:
                        item["event"].set()
                finally:
                    done_event.set()
            
            # Khởi chạy luồng sản xuất và luồng tải TTS tuần tự
            from streamlit.runtime.scriptrunner import add_script_run_ctx
            
            t_prod = threading.Thread(target=producer_func, args=(assistant_inst, cleaned_question, tts_enabled), daemon=True)
            add_script_run_ctx(t_prod)
            t_prod.start()
            
            t_download = threading.Thread(target=tts_downloader_worker, daemon=True)
            add_script_run_ctx(t_download)
            t_download.start()
            
            # Luồng Consumer (Main thread): Lấy câu và hiển thị/phát đồng bộ sau khi âm thanh tải xong
            response = ""
            sentence = ""
            first_chunk = True
            
            while not done_event.is_set() or not playback_queue.empty():
                try:
                    item = playback_queue.get(timeout=0.05)
                    sentence = item["text"]
                    
                    # Chờ tải xong âm thanh câu hiện tại (nếu có tts)
                    item["event"].wait()
                    audio_bytes = item["audio"]
                    
                    if first_chunk:
                        first_chunk = False
                    
                    # Phát âm thanh: Gửi qua MQTT xuống Loa MAX98375A trên Pi 5
                    if audio_bytes and tts_enabled:
                        if avatar_server is not None:
                            avatar_server.set_speaking(True)
                            avatar_server.set_thinking(False)  # Tắt suy nghĩ khi bắt đầu phát câu này
                            try:
                                avatar_server.publish_audio_to_pi(audio_bytes)
                            except Exception as mqtt_err:
                                print(f"Lỗi gửi âm thanh TTS xuống Pi 5: {mqtt_err}")
                    else:
                        # Keep the turn locked until this sentence's subtitle
                        # and every later sentence have completed.
                        pass
                    
                    # Hiển thị từng từ trong phụ đề lớn theo tốc độ phát âm thanh
                    words = sentence.split(" ")
                    word_delay = 0.25  # Tốc độ đọc tự nhiên mặc định nếu xảy ra lỗi tải âm thanh
                    if audio_bytes and tts_enabled:
                        word_delay = (len(audio_bytes) / 6500.0) / len(words) if len(words) > 0 else 0.25
                        word_delay = max(0.06, min(0.30, word_delay))
                    elif not tts_enabled:
                        word_delay = 0.02
                        
                    sentence_response = ""
                    for word in words:
                        if not word:
                            continue
                        sentence_response += word + " "
                        response += word + " "
                        subtitle_placeholder.markdown(
                            f'<div style="text-align: center; padding: 5px 40px; margin-top: -25px; min-height: 80px;">'
                            f'<div style="font-size: 1.4rem; font-weight: 700; color: #00F3FF; text-shadow: 0 0 10px rgba(0, 243, 255, 0.5); font-family: \'Inter\', sans-serif; line-height: 1.5;">'
                            f'{sentence_response}▌'
                            f'</div>'
                            f'</div>',
                            unsafe_allow_html=True
                        )
                        time.sleep(word_delay)
                    
                except queue.Empty:
                    time.sleep(0.02)
                    
            # Hiển thị phụ đề câu cuối cùng sau khi nói xong (không gom toàn bộ đoạn để tránh làm chật giao diện)
            subtitle_placeholder.markdown(
                f'<div style="text-align: center; padding: 5px 40px; margin-top: -25px; min-height: 80px;">'
                f'<div style="font-size: 1.4rem; font-weight: 700; color: #00F3FF; text-shadow: 0 0 10px rgba(0, 243, 255, 0.5); font-family: \'Inter\', sans-serif; line-height: 1.5;">'
                f'{sentence}'
                f'</div>'
                f'</div>',
                unsafe_allow_html=True
            )
            
            if avatar_server is not None:
                avatar_server.set_thinking(False)
                avatar_server.set_speaking(False)
            
            # Lưu lịch sử trò chuyện
            st.session_state.messages.append({"role": "user", "content": question})
            st.session_state.messages.append({"role": "assistant", "content": response})
            
            # Ghi log phiên trò chuyện phục vụ theo dõi thời gian thực
            try:
                from src.voice_listener import log
                log(f"👤 [USER QUESTION]: {question}")
                log(f"🤖 [ROBOT ANSWER]: {response.strip()}")
            except Exception:
                pass
            
            # Kích hoạt lại listener ngầm sau khi hoàn thành câu trả lời của Adam
            if wake_listener is not None:
                wake_listener.start()
            
            # Đánh dấu tự động reset nếu kết thúc cuộc nói chuyện.
            # Chỉ kết thúc khi scope_guard cho phép social VÀ là lời tạm biệt thực sự.
            # Không kết thúc vì cảm ơn, injection, ngoài phạm vi hay câu hỏi nội dung.
            from src.assistant import normalize_text
            q_norm = normalize_text(question)
            end_scope = assistant_inst.scope_guard.classify(question)
            end_allowed = bool(getattr(end_scope, "allowed", False))
            end_domain = getattr(end_scope, "matched_domain", None)
            if end_allowed and end_domain == "social" and assistant_inst._is_real_goodbye(question):
                assistant_inst.end_session(reason="goodbye")
                if avatar_server is not None:
                    with avatar_server.STATE_LOCK:
                        avatar_server.STATE["conversation_active"] = False
                
                # Chờ 2.5 giây để người dùng đọc nốt và nghe xong câu chào tạm biệt của AI
                time.sleep(2.5)
                
                # Reset về trang tương tác ở chế độ chờ (Waiting Mode) giống lúc mới vào ứng dụng
                st.session_state.page = "interaction"
                st.session_state.messages = [
                    {"role": "assistant", "content": "Dạ xin chào! Em là Adam, Robot dịch vụ tư vấn tuyển sinh của Khoa Công nghệ Cơ khí IUH. Em có thể giúp gì cho quý phụ huynh và các bạn học sinh hôm nay ạ?"}
                ]
                st.rerun()
                
        except Exception as e:
            subtitle_placeholder.error(f"Đã xảy ra lỗi: {e}")
            if avatar_server is not None:
                avatar_server.set_thinking(False)
                avatar_server.set_speaking(False)
            if wake_listener is not None and not wake_listener.running:
                wake_listener.start()


    st.markdown("<script>startIdleAnimations();</script>", unsafe_allow_html=True)
    
    # Vòng lặp chờ lệnh từ WakeWordListener chạy ngầm
    while True:
        time.sleep(0.2)
        if avatar_server is not None:
            query = avatar_server.claim_voice_query()
            state_changed = False
            with avatar_server.STATE_LOCK:
                # Kiểm tra xem trạng thái conversation_active có thay đổi để kích hoạt rerun cập nhật giao diện
                current_active = avatar_server.STATE.get("conversation_active", False)
                if current_active != st.session_state.get("conversation_active_state", False):
                    assistant_inst = st.session_state.get("assistant")
                    if assistant_inst is not None:
                        if current_active:
                            assistant_inst.start_session(force_new=True)
                        else:
                            assistant_inst.end_session(reason="conversation_inactive")
                    st.session_state.conversation_active_state = current_active
                    state_changed = True
                    
            if query:
                st.session_state.voice_question = query
                st.rerun()
            elif state_changed:
                st.rerun()
