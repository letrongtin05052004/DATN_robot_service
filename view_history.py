#!/usr/bin/env python3
"""
Công cụ kiểm tra & liệt kê lịch sử của Antigravity và Codex trên Ubuntu
"""
import os
import glob
import sqlite3
import json
from datetime import datetime

def format_time(ts):
    if not ts:
        return "N/A"
    try:
        if isinstance(ts, (int, float)):
            if ts > 1e11:  # ms
                ts = ts / 1000.0
            return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
        return str(ts)[:19]
    except Exception:
        return str(ts)

def print_section(title):
    print("\n" + "=" * 60)
    print(f" {title}")
    print("=" * 60)

def check_antigravity_history():
    print_section("LỊCH SỬ ANTIGRAVITY (IDE & SESSIONS)")
    conv_dir = os.path.expanduser("~/.gemini/antigravity-ide/conversations")
    brain_dir = os.path.expanduser("~/.gemini/antigravity-ide/brain")

    print(f"📁 Thư mục lưu trữ hội thoại: {conv_dir}")
    print(f"🧠 Thư mục lưu trữ não/logs:  {brain_dir}")

    db_files = glob.glob(os.path.join(conv_dir, "*.db"))
    if not db_files:
        print("  (Chưa có phiên hội thoại nào được ghi nhận)")
        return

    print(f"\nTìm thấy {len(db_files)} phiên hội thoại gần đây:")
    for db_path in sorted(db_files, key=os.path.getmtime, reverse=True):
        conv_id = os.path.basename(db_path).replace(".db", "")
        mtime = format_time(os.path.getmtime(db_path))
        size_kb = os.path.getsize(db_path) / 1024

        first_prompt = "N/A"
        try:
            conn = sqlite3.connect(db_path)
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table';")
            tables = [r[0] for r in cur.fetchall()]
            if "messages" in tables:
                cur.execute("SELECT text FROM messages WHERE role='user' ORDER BY rowid ASC LIMIT 1;")
                row = cur.fetchone()
                if row and row[0]:
                    first_prompt = row[0][:70].replace("\n", " ")
            elif "conversations" in tables:
                cur.execute("SELECT title FROM conversations LIMIT 1;")
                row = cur.fetchone()
                if row and row[0]:
                    first_prompt = row[0][:70].replace("\n", " ")
            conn.close()
        except Exception:
            pass

        print(f"  • ID: {conv_id[:12]}... | Cập nhật: {mtime} | Dung lượng: {size_kb:.1f} KB")
        if first_prompt != "N/A":
            print(f"    Tiêu đề/Prompt: \"{first_prompt}\"")

def check_codex_history():
    print_section("LỊCH SỬ CODEX CLI")
    codex_home = os.path.expanduser("~/.codex")
    print(f"📁 Thư mục lưu trữ Codex: {codex_home}")

    state_db = os.path.join(codex_home, "state_5.sqlite")
    log_db = os.path.join(codex_home, "logs_2.sqlite")

    if os.path.exists(state_db):
        try:
            conn = sqlite3.connect(state_db)
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table';")
            tables = [r[0] for r in cur.fetchall()]
            print(f"✓ CSDL Trạng thái: {state_db} (Bảng: {', '.join(tables[:5])})")
            conn.close()
        except Exception as e:
            print(f"! Lỗi đọc state DB: {e}")

    if os.path.exists(log_db):
        size_kb = os.path.getsize(log_db) / 1024
        print(f"✓ CSDL Nhật ký (Logs): {log_db} ({size_kb:.1f} KB)")

    print("\nCác lệnh xem và tiếp tục lịch sử Codex qua Terminal:")
    print("  - codex resume          : Mở danh sách chọn phiên trước đó để tiếp tục")
    print("  - codex resume --last   : Tiếp tục phiên gần đây nhất")
    print("  - codex fork            : Phân nhánh từ phiên cũ để thử nghiệm phương án mới")
    print("  - codex doctor          : Kiểm tra tình trạng sức khỏe của cơ sở dữ liệu và kết nối")

def check_ide_local_history():
    print_section("LOCAL FILE HISTORY (TIMELINE TRONG IDE)")
    hist_dir = os.path.expanduser("~/.config/Antigravity IDE/User/History")
    settings_file = os.path.expanduser("~/.config/Antigravity IDE/User/settings.json")
    print(f"📁 Thư mục lưu File Timeline: {hist_dir}")
    if os.path.exists(hist_dir):
        entries = os.listdir(hist_dir)
        print(f"✓ Đang lưu trữ {len(entries)} mục file đã chỉnh sửa.")
    print(f"✓ Cấu hình lưu trữ trong: {settings_file}")
    print("  (Có thể xem lại lịch sử từng file tại thanh bên: Outline -> TIMELINE)")

if __name__ == "__main__":
    check_antigravity_history()
    check_codex_history()
    check_ide_local_history()
    print("\n" + "=" * 60 + "\n")
