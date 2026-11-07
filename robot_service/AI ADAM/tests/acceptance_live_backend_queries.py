import os
import sys
import time

os.environ["PYTHONUTF8"] = "1"
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import robot_backend
from src import camera_server
from src import config

def run_acceptance_queries():
    print("=" * 65)
    print("3. ACCEPTANCE: CHẠY CÂU DATABASE VÀ 2 CÂU DEEPSEEK QUA ROBOT_BACKEND")
    print("=" * 65)

    # Khởi động camera_server để kết nối MQTT broker Pi
    print("\n[ACCEPTANCE] Khởi động camera_server kết nối MQTT Pi...")
    camera_server.start(port=8010)
    time.sleep(2.0)

    print("[ACCEPTANCE] Khởi tạo RobotBackendService...")
    service = robot_backend.RobotBackendService()

    queries = [
        ("DATABASE / CACHED", "Khoa Cơ khí thành lập năm nào?"),
        ("DEEPSEEK 1 (Giới thiệu ngành)", "Hãy giới thiệu ngắn gọn về ngành Kỹ thuật Cơ khí tại IUH."),
        ("DEEPSEEK 2 (Nhiều ý / Danh sách)", "Kể tên ba hướng nghiên cứu nổi bật của Khoa Cơ khí."),
    ]

    for idx, (q_type, q_text) in enumerate(queries, start=1):
        print("\n" + "-" * 60)
        print(f"[TEST RUN {idx}/3] [{q_type}]")
        print(f"Câu hỏi: '{q_text}'")
        print("-" * 60)

        t_start = time.monotonic()
        try:
            service.process_question(q_text)
        except Exception as e:
            print(f"Lỗi khi xử lý câu hỏi: {e}")
            raise e

        t_elapsed = time.monotonic() - t_start
        print(f"-> Hoàn tất xử lý câu hỏi trong {t_elapsed:.2f}s.")
        time.sleep(2.0)

    camera_server.stop()
    print("\n" + "=" * 65)
    print("-> TẤT CẢ 3 CÂU HỎI BACKEND ĐỀU ĐÃ XỬ LÝ VÀ PHÁT AUDIO XONG THÀNH CÔNG!")
    print("=" * 65)

if __name__ == "__main__":
    run_acceptance_queries()
