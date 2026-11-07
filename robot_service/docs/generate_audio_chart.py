import matplotlib.pyplot as plt
import numpy as np
import os
import shutil

# Cấu hình font tiếng Việt và giao diện chuyên nghiệp
plt.rcParams['font.sans-serif'] = ['Segoe UI', 'Arial', 'Tahoma']
plt.rcParams['axes.unicode_minus'] = False
plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6), dpi=300)

scenarios = [
    'Phòng tĩnh lặng\n(Noise Floor)',
    'Loa Pi phát thử\n(gTTS Gain 0.7)',
    'Người nói thử\n(test_mic_record)',
    'Người nói live\n(main.py -> MQTT)'
]

# Dữ liệu đo đạc
rms_dbfs = [-59.73, -50.25, -31.08, -30.14]
peak_dbfs = [-46.07, -30.81, -16.26, -11.48]

rms_pcm = [19, 101, 915, 1019]
peak_pcm = [125, 943, 5043, 8740]
vad_thresh = [180, 180, 1200, 180]

x = np.arange(len(scenarios))
width = 0.35

# ==============================================================================
# ĐỒ THỊ 1: MỨC NĂNG LƯỢNG ÂM HỌC (dBFS) VÀ CÁC NGƯỠNG AN TOÀN
# ==============================================================================
rects1 = ax1.bar(x - width/2, rms_dbfs, width, label='Mức trung bình RMS (dBFS)', color='#2b5c8f', edgecolor='black', alpha=0.9)
rects2 = ax1.bar(x + width/2, peak_dbfs, width, label='Mức đỉnh Peak (dBFS)', color='#e06666', edgecolor='black', alpha=0.9)

# Vùng tối ưu cho AI nhận dạng giọng nói (-32 dBFS đến -20 dBFS)
ax1.axhspan(-32, -20, color='#93c47d', alpha=0.25, label='Vùng tối ưu AI STT (-32 đến -20 dBFS)')

# Đường Clipping (0 dBFS)
ax1.axhline(0, color='red', linestyle='--', linewidth=1.5, label='Ngưỡng vỡ tiếng Clipping (0 dBFS)')

# Chú thích mức headroom an toàn cho người nói live
ax1.annotate('Khoảng an toàn Headroom: 11.48 dB\n(Không bị Clipping - 0%)',
             xy=(3 + width/2, -11.48), xytext=(2.1, -4.5),
             arrowprops=dict(facecolor='black', shrink=0.08, width=1.2, headwidth=6),
             fontsize=9, fontweight='bold', bbox=dict(boxstyle="round,pad=0.3", fc="#fff2cc", ec="#d6b656"))

ax1.set_ylabel('Mức âm lượng (dBFS)', fontsize=11, fontweight='bold')
ax1.set_title('(A) Mức năng lượng âm học & Khoảng an toàn (dBFS)', fontsize=12, fontweight='bold', pad=12)
ax1.set_xticks(x)
ax1.set_xticklabels(scenarios, fontsize=9.5)
ax1.set_ylim(-70, 5)
ax1.legend(loc='lower right', fontsize=8.5, framealpha=0.9)

# Ghi giá trị số lên từng cột
for rect in rects1:
    h = rect.get_height()
    ax1.annotate(f'{h:.1f}',
                 xy=(rect.get_x() + rect.get_width() / 2, h),
                 xytext=(0, -12), textcoords="offset points",
                 ha='center', va='top', fontsize=8, color='white', fontweight='bold')

for rect in rects2:
    h = rect.get_height()
    ax1.annotate(f'{h:.1f}',
                 xy=(rect.get_x() + rect.get_width() / 2, h),
                 xytext=(0, 3), textcoords="offset points",
                 ha='center', va='bottom', fontsize=8, fontweight='bold', color='#a61c1c')

# ==============================================================================
# ĐỒ THỊ 2: BIÊN ĐỘ TUYẾN TÍNH PCM 16-BIT & NGƯỠNG VAD
# ==============================================================================
rects3 = ax2.bar(x - width/2, rms_pcm, width, label='RMS PCM 16-bit', color='#3d85c6', edgecolor='black', alpha=0.9)
rects4 = ax2.bar(x + width/2, peak_pcm, width, label='Peak PCM 16-bit', color='#f6b26b', edgecolor='black', alpha=0.9)
ax2.plot(x, vad_thresh, color='#cc0000', marker='o', linewidth=2, label='Ngưỡng kích hoạt VAD')

ax2.set_ylabel('Biên độ số nguyên (0 - 32767)', fontsize=11, fontweight='bold')
ax2.set_title('(B) Biên độ số PCM 16-bit & Ngưỡng cắt VAD', fontsize=12, fontweight='bold', pad=12)
ax2.set_xticks(x)
ax2.set_xticklabels(scenarios, fontsize=9.5)
ax2.set_yscale('log')
ax2.set_ylim(10, 45000)
ax2.legend(loc='upper left', fontsize=8.5, framealpha=0.9)

# Ghi chú giá trị Peak
for rect in rects4:
    h = rect.get_height()
    ax2.annotate(f'{int(h)}',
                 xy=(rect.get_x() + rect.get_width() / 2, h),
                 xytext=(0, 3), textcoords="offset points",
                 ha='center', va='bottom', fontsize=8, fontweight='bold')

plt.suptitle('ĐÁNH GIÁ THỰC NGHIỆM ĐƯỜNG THU MICRO INMP441 - ROBOT AI ADAM\n(Đo kiểm trên Raspberry Pi 5 - Cấu hình ALSA Boosted Mic +10dB)',
             fontsize=13, fontweight='bold', y=0.99)
plt.tight_layout()

# Lưu file vào thư mục docs và artifact directory
output_doc = r'd:\robot_service\docs\audio_benchmark_chart.png'
fig.savefig(output_doc, bbox_inches='tight', dpi=300)
print(f"Saved chart to {output_doc}")

artifact_dir = r'C:\Users\acer\.gemini\antigravity-ide\brain\4afbbd86-d906-4cf9-9ba1-1f825541182f'
if os.path.exists(artifact_dir):
    artifact_path = os.path.join(artifact_dir, 'audio_benchmark_chart.png')
    shutil.copyfile(output_doc, artifact_path)
    print(f"Copied chart to {artifact_path}")
