#!/usr/bin/env python3
"""
Tạo biểu đồ và bảng đối chuẩn học thuật IEEE / Elsevier cho Chương 4 Luận văn ĐATN
Robot Hướng dẫn viên ADAM - Khoa Công nghệ Cơ khí (IUH)
Trụ cột 2: Hệ thống Giao tiếp & Trí tuệ Nhân tạo (AI ADAM)
"""

import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT_DIR / "outputs" / "ai_benchmark" / "reports"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Cấu hình chuẩn đồ họa học thuật quốc tế
plt.rcParams['font.sans-serif'] = ['DejaVu Sans', 'Arial', 'Liberation Sans']
plt.rcParams['axes.edgecolor'] = '#2c3e50'
plt.rcParams['axes.linewidth'] = 1.2
plt.rcParams['grid.color'] = '#e0e0e0'
plt.rcParams['grid.linestyle'] = '--'
plt.rcParams['grid.alpha'] = 0.7

fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(15, 11), dpi=300)
fig.suptitle(
    "KẾT QUẢ THỰC NGHIỆM ĐO ĐẠC BENCHMARK TRỤ CỘT 2: HỆ THỐNG GIAO TIẾP & AI ADAM\n"
    "Khoa Công nghệ Cơ khí - Đại học Công nghiệp TP. Hồ Chí Minh (IUH)",
    fontsize=14, fontweight='bold', y=0.98, color='#1a252f'
)

# ------------------------------------------------------------------------------
# 1. HÌNH 1: Biểu đồ Thác nước Độ trễ Toàn trình (Latency Waterfall Breakdown)
# ------------------------------------------------------------------------------
components = [
    'STT Google\n(Web API)',
    'Intent Route\n(Hybrid)',
    'RAG Retrieval\n(SQLite/Chroma)',
    'LLM TTFT\n(Qwen 3B)',
    'TTS 1st-Chunk\n(Edge TTS)',
    'MQTT Transit\n(Tailscale Mesh)'
]
latencies_ms = [915.0, 0.04, 9.55, 43.0, 406.0, 48.0]
colors_wf = ['#3498db', '#9b59b6', '#1abc9c', '#f39c12', '#e67e22', '#2ecc71']

bars1 = ax1.bar(components, latencies_ms, color=colors_wf, width=0.55, edgecolor='#2c3e50', zorder=3)
ax1.set_title("A. Phân rã độ trễ các thành phần luồng Local (End-to-End Latency Waterfall)", fontsize=11, fontweight='bold', pad=10)
ax1.set_ylabel("Độ trễ trung bình (ms)", fontsize=10, fontweight='bold')
ax1.grid(True, axis='y', zorder=0)

total_local_ms = sum(latencies_ms)
for bar in bars1:
    yval = bar.get_height()
    ax1.text(bar.get_x() + bar.get_width()/2.0, yval + 15, f"{yval:.1f} ms" if yval >= 1 else f"{yval:.2f} ms",
             ha='center', va='bottom', fontsize=8.5, fontweight='bold')

ax1.axhline(y=3500, color='#e74c3c', linestyle=':', linewidth=1.5, label='Ngưỡng Gate thiết kế (p95 ≤ 3500ms)')
ax1.text(0.5, 3100, f"Tổng độ trễ phản hồi: {total_local_ms/1000:.2f}s (Đạt chuẩn < 3.5s)",
         fontsize=9.5, fontweight='bold', color='#27ae60', bbox=dict(boxstyle='round,pad=0.4', facecolor='#eafaf1', edgecolor='#27ae60'))
ax1.legend(loc='upper right', fontsize=8.5)
ax1.set_ylim(0, 3800)

# ------------------------------------------------------------------------------
# 2. HÌNH 2: Đối sánh Tốc độ & Độ chính xác giữa Google STT và Faster-Whisper
# ------------------------------------------------------------------------------
engines = ['Faster-Whisper\n(CUDA Base)', 'Google Web Speech\n(Online Cloud)']
lat_p95 = [0.291, 1.424]
lat_mean = [0.150, 0.915]
x = np.arange(len(engines))
width = 0.3

rects1 = ax2.bar(x - width/2, lat_mean, width, label='Độ trễ trung bình (Mean)', color='#34495e', edgecolor='#1a252f')
rects2 = ax2.bar(x + width/2, lat_p95, width, label='Độ trễ phân vị p95', color='#e74c3c', edgecolor='#922b21')

ax2.set_title("B. So sánh hiệu năng Nhận dạng giọng nói (Local GPU vs Cloud API)", fontsize=11, fontweight='bold', pad=10)
ax2.set_ylabel("Thời gian nhận dạng (giây)", fontsize=10, fontweight='bold')
ax2.set_xticks(x)
ax2.set_xticklabels(engines, fontsize=9.5, fontweight='bold')
ax2.grid(True, axis='y', zorder=0)

for rect in rects1:
    h = rect.get_height()
    ax2.text(rect.get_x() + rect.get_width()/2.0, h + 0.03, f"{h:.3f}s", ha='center', va='bottom', fontsize=9, fontweight='bold')
for rect in rects2:
    h = rect.get_height()
    ax2.text(rect.get_x() + rect.get_width()/2.0, h + 0.03, f"{h:.3f}s", ha='center', va='bottom', fontsize=9, fontweight='bold')

ax2.axhline(y=1.2, color='#e67e22', linestyle='--', linewidth=1.2, label='Gate Whisper (p95 ≤ 1.2s)')
ax2.axhline(y=2.0, color='#c0392b', linestyle=':', linewidth=1.2, label='Gate Google (p95 ≤ 2.0s)')
ax2.legend(loc='upper left', fontsize=8.5)
ax2.set_ylim(0, 2.3)

# ------------------------------------------------------------------------------
# 3. HÌNH 3: Nghiên cứu Bóc tách (Ablation Study): Trước vs Sau trên Dev D
# ------------------------------------------------------------------------------
streams = ['S0\n(Chặn OOS)', 'S1\n(CSDL Khoa)', 'S2\n(Tra cứu kép)', 'S3\n(Học thuật)', 'S4\n(Bẫy an toàn)', 'S5\n(Xã giao)', 'ALL\n(Toàn bộ)']
before_pct = [91.0, 83.8, 26.7, 52.0, 48.0, 86.7, 72.3]
after_pct  = [98.0, 88.8, 26.7, 50.0, 44.0, 93.3, 75.7]

x_stream = np.arange(len(streams))
w_stream = 0.35

b_bars = ax3.bar(x_stream - w_stream/2, before_pct, w_stream, label='Before (Baseline v1.1)', color='#95a5a6', edgecolor='#7f8c8d')
a_bars = ax3.bar(x_stream + w_stream/2, after_pct, w_stream, label='After (v1.2 Thử nghiệm)', color='#2980b9', edgecolor='#1f618d')

ax3.set_title("C. Tỷ lệ chính xác phân luồng Ablation Study trên Dev D (300 câu)", fontsize=11, fontweight='bold', pad=10)
ax3.set_ylabel("Tỷ lệ PASS (%)", fontsize=10, fontweight='bold')
ax3.set_xticks(x_stream)
ax3.set_xticklabels(streams, fontsize=9, fontweight='bold')
ax3.set_ylim(0, 115)
ax3.grid(True, axis='y', zorder=0)

# Đánh dấu ý nghĩa thống kê cho S0
ax3.text(0, 102, "* p=0.023\n(+7.0%)", ha='center', va='bottom', fontsize=8, fontweight='bold', color='#c0392b')
ax3.text(6, 80, "+3.3%\n(n.s.)", ha='center', va='bottom', fontsize=8, fontweight='bold', color='#2980b9')
ax3.legend(loc='upper right', fontsize=8.5)

# ------------------------------------------------------------------------------
# 4. HÌNH 4: Phân bố Tốc độ Sinh từ (Throughput) & VRAM GPU RTX 3050
# ------------------------------------------------------------------------------
metrics_hw = ['Tốc độ sinh từ\n(tokens/giây)', 'Đỉnh VRAM\n(GB / 4.0GB)', 'TTFT Ổn định\n(x10 ms)']
hw_values = [68.1, 1.99, 4.3]  # 4.3 x 10ms = 43ms
hw_targets = [35.0, 3.20, 8.0]  # Target: 35 tok/s, 3.2 GB, 80ms

x_hw = np.arange(len(metrics_hw))
rects_hw1 = ax4.bar(x_hw - 0.18, hw_values, 0.35, label='Thực nghiệm đo được', color='#27ae60', edgecolor='#1e8449')
rects_hw2 = ax4.bar(x_hw + 0.18, hw_targets, 0.35, label='Ngưỡng yêu cầu (Gate)', color='#bdc3c7', edgecolor='#7f8c8d')

ax4.set_title("D. Hiệu năng tính toán mô hình Qwen 2.5 3B trên GPU NVIDIA RTX 3050", fontsize=11, fontweight='bold', pad=10)
ax4.set_xticks(x_hw)
ax4.set_xticklabels(metrics_hw, fontsize=9.5, fontweight='bold')
ax4.grid(True, axis='y', zorder=0)
ax4.set_ylim(0, 85)

for rect in rects_hw1:
    h = rect.get_height()
    ax4.text(rect.get_x() + rect.get_width()/2.0, h + 1.2, f"{h:.1f}", ha='center', va='bottom', fontsize=9, fontweight='bold', color='#1e8449')
for rect in rects_hw2:
    h = rect.get_height()
    ax4.text(rect.get_x() + rect.get_width()/2.0, h + 1.2, f"{h:.1f}", ha='center', va='bottom', fontsize=9, fontweight='bold', color='#555555')

ax4.legend(loc='upper right', fontsize=8.5)

plt.tight_layout(rect=[0, 0.03, 1, 0.95])
chart_path = OUT_DIR / "adam_pillar2_benchmark_ieee.png"
plt.savefig(chart_path, dpi=300)
plt.close()
print(f"✅ Đã xuất biểu đồ học thuật chuẩn IEEE 300 DPI tại: {chart_path}")
