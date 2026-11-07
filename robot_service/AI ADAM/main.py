import sys

# Định cấu hình stdout/stderr sang UTF-8 để hỗ trợ tiếng Việt trên console Windows
if sys.platform.startswith('win'):
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')

from src.assistant import AdmissionAssistant
from src import camera_server

def main():
    try:
        # Khởi động MQTT Client kết nối tới Pi 5 (Camera & Micro)
        camera_server.start(port=8008)
        assistant = AdmissionAssistant()
    except Exception as e:
        print(f"Loi khoi dong he thong: {e}")
        sys.exit(1)

        
    print("\nAdam: \x1b[3mDạ em chào anh/chị và các bạn học sinh, em là Adam - Trợ lý tuyển sinh Khoa Công nghệ Cơ khí IUH. Em có thể giúp gì cho anh/chị hôm nay ạ?\x1b[0m")
    
    while True:
        try:
            question = input("\nUser: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nAdam: Tạm biệt quý phụ huynh và các bạn học sinh!")
            break
            
        if not question:
            continue
            
        if question.lower() == 'q':
            print("Adam: Cảm ơn anh/chị và các bạn học sinh đã quan tâm đến Khoa Công nghệ Cơ khí IUH. Tạm biệt và hẹn gặp lại!")
            break
            
        if question.lower() == 'rebuild':
            try:
                assistant = AdmissionAssistant(force_rebuild=True)
            except Exception as e:
                print(f"Loi rebuild database: {e}")
            continue
            
        try:
            response = assistant.ask(question)
            print(f"\nAdam: \x1b[3m{response}\x1b[0m")
            
            # Reset conversation if user said goodbye or thanks
            from src.assistant import normalize_text
            import time
            import os
            q_norm = normalize_text(question)
            if any(term in q_norm for term in ["cam on", "tam biet", "hen gap lai"]):
                time.sleep(2)
                os.system('cls' if os.name == 'nt' else 'clear')
                print("\n==================================================================================")
                print("Adam: \x1b[3mDạ em chào anh/chị và các bạn học sinh, em là Adam - Trợ lý tuyển sinh Khoa Công nghệ Cơ khí IUH. Em có thể giúp gì cho anh/chị hôm nay ạ?\x1b[0m")
        except Exception as e:
            print(" " * 30, end="\r")
            print(f"Loi: {e}")


if __name__ == "__main__":
    main()