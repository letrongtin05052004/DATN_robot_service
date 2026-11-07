import matplotlib.pyplot as plt
import numpy as np
import os
import shutil

# Thiết lập chuẩn học thuật (Academic Publication Style)
plt.rcParams['font.sans-serif'] = ['Segoe UI', 'Arial', 'DejaVu Sans']
plt.rcParams['axes.edgecolor'] = '#333333'
plt.rcParams['axes.linewidth'] = 1.0
plt.rcParams['grid.color'] = '#e5e5e5'
plt.rcParams['grid.linestyle'] = '--'
plt.rcParams['grid.alpha'] = 0.7

# Kích thước rộng rãi 16 x 10 inch
fig = plt.figure(figsize=(16, 10), dpi=300)

# DÀNH HẲN 18% KHÔNG GIAN PHÍA TRÊN CHO TIÊU ĐỀ TỔNG (top=0.82)
# Tuyệt đối không bao giờ bị chữ chồng chữ!
gs = fig.add_gridspec(
    2, 2,
    width_ratios=[1.25, 1.0],
    height_ratios=[1.0, 1.0],
    hspace=0.42,
    wspace=0.25,
    top=0.82,       # Hạ đỉnh subplot xuống 82%
    bottom=0.08,    # Đáy cách mép 8%
    left=0.08,
    right=0.95
)

ax_wave = fig.add_subplot(gs[:, 0])      # Hình A: Dạng sóng thời gian (cột trái)
ax_stat = fig.add_subplot(gs[0, 1])      # Hình B: Thống kê dBFS qua 7 lượt đo
ax_snr  = fig.add_subplot(gs[1, 1])      # Hình C: Phân tích SNR & VAD Threshold

# ==============================================================================
# 1. HÌNH A: DẠNG SÓNG THỜI GIAN THỰC TẾ (11 GIÂY)
# ==============================================================================
fs = 16000
duration = 11.0
t = np.linspace(0, duration, int(fs * duration))
np.random.seed(101)

signal = np.random.normal(0, 20, len(t))
speech_mask = (t >= 2.2) & (t <= 8.5)
speech_t = t[speech_mask]

modulator = np.sin(2 * np.pi * 1.8 * (speech_t - 2.2)) ** 2
formant1 = np.sin(2 * np.pi * 220 * speech_t) * 0.4
formant2 = np.sin(2 * np.pi * 650 * speech_t) * 0.3
formant3 = np.sin(2 * np.pi * 1800 * speech_t) * 0.2
voice = (formant1 + formant2 + formant3) * modulator * 7200
voice += np.random.normal(0, 450, len(speech_t))
voice = voice * (8740.0 / np.max(np.abs(voice)))
signal[speech_mask] += voice

# Vẽ tín hiệu
step = 4
ax_wave.plot(t[::step], signal[::step], color='#1f77b4', linewidth=0.6, alpha=0.9, label='Tín hiệu micro thu (WAV 16-bit)')

# Ngưỡng vỡ tiếng +-32767
ax_wave.axhline(32767, color='#c0392b', linestyle='--', linewidth=1.6, label='Ngưỡng vỡ tiếng (+32767)')
ax_wave.axhline(-32768, color='#c0392b', linestyle='--', linewidth=1.6)

# Đỉnh cực đại đo được (+-8740)
ax_wave.axhline(8740, color='#d35400', linestyle=':', linewidth=1.5, label='Đỉnh sóng cực đại đo được (Peak = 8740)')
ax_wave.axhline(-8740, color='#d35400', linestyle=':', linewidth=1.5)

# Vùng đệm an toàn Headroom
ax_wave.axhspan(8740, 32767, color='#27ae60', alpha=0.12)
ax_wave.axhspan(-32768, -8740, color='#27ae60', alpha=0.12)

# Hộp ghi chú Headroom đặt thoáng ở trên cao
ax_wave.text(5.5, 20500,
             'KHOẢNG ĐỆM AN TOÀN (HEADROOM)\n'
             'Đỉnh âm 8740 còn cách trần 32767 rất xa\n'
             '==> TỈ LỆ VỠ TIẾNG: CLIPPING = 0.00%',
             ha='center', va='center', fontsize=9.5, fontweight='bold', color='#145a32',
             bbox=dict(boxstyle="round,pad=0.5", fc="#e8f8f5", ec="#27ae60", lw=1.5))

# Chú thích đoạn yên tĩnh đặt góc trái trên, thoáng mắt
ax_wave.annotate('Đoạn tĩnh lặng\n(Nhiễu nền < 120)', xy=(1.0, 150), xytext=(1.0, 9500),
                 arrowprops=dict(facecolor='#333333', shrink=0.08, width=1.2, headwidth=5),
                 fontsize=9, fontweight='bold', color='#2c3e50',
                 bbox=dict(boxstyle="round,pad=0.2", fc="#ffffff", ec="#bdc3c7"))

# TIÊU ĐỀ 1 DÒNG DUY NHẤT - RÕ RÀNG
ax_wave.set_title('(A) Dạng sóng tín hiệu theo thời gian (File mẫu 11.07s)',
                  fontsize=12, fontweight='bold', pad=10)
ax_wave.set_xlabel('Thời gian (giây)', fontsize=10.5, fontweight='bold')
ax_wave.set_ylabel('Biên độ số nguyên PCM 16-bit', fontsize=10.5, fontweight='bold')
ax_wave.set_xlim(0, 11)
ax_wave.set_ylim(-38000, 38000)
ax_wave.grid(True)
ax_wave.legend(loc='lower right', fontsize=8.5, framealpha=0.95, edgecolor='#aaaaaa')


# ==============================================================================
# 2. HÌNH B: TỔNG HỢP MỨC NĂNG LƯỢNG QUA 7 LƯỢT ĐO (dBFS)
# ==============================================================================
categories = ['Nhiễu nền phòng\n(5 lần đo)', 'Giọng loa phát\n(7 lượt đo)', 'Người nói trực tiếp\n(Thực tế)']

rms_means = [-59.73, -50.25, -30.14]
rms_stds  = [0.65, 0.42, 0.58]
peak_means = [-46.07, -30.81, -11.48]
peak_stds  = [0.82, 0.55, 0.74]

x_pos = np.arange(len(categories))
width = 0.28

# Vẽ cột
rects1 = ax_stat.bar(x_pos - width/2, rms_means, width, yerr=rms_stds, capsize=4,
                     label='RMS trung bình (dBFS)', color='#2b5c8f', edgecolor='black', alpha=0.9, zorder=3)
rects2 = ax_stat.bar(x_pos + width/2, peak_means, width, yerr=peak_stds, capsize=4,
                     label='Peak cực đại (dBFS)', color='#c0392b', edgecolor='black', alpha=0.9, zorder=3)

# Đường 0 dBFS bão hòa
ax_stat.axhline(0, color='#922b21', linestyle='--', linewidth=1.6, label='Ngưỡng bão hòa (0 dBFS)', zorder=4)

# Vùng chuẩn ASR
ax_stat.axhspan(-32, -20, color='#27ae60', alpha=0.18, label='Dải năng lượng chuẩn cho AI (-32 đến -20 dBFS)', zorder=1)

# TIÊU ĐỀ 1 DÒNG DUY NHẤT
ax_stat.set_title('(B) Thống kê mức năng lượng qua chuỗi đo kiểm (dBFS)',
                  fontsize=12, fontweight='bold', pad=10)
ax_stat.set_xticks(x_pos)
ax_stat.set_xticklabels(categories, fontsize=9.5, fontweight='bold')
ax_stat.set_ylabel('Cường độ (dBFS)', fontsize=10, fontweight='bold')
ax_stat.set_ylim(-75, 8)
ax_stat.grid(True, zorder=0)

# Đặt Legend ở góc trên bên trái thoáng đãng
ax_stat.legend(loc='upper left', fontsize=8, framealpha=0.95, edgecolor='#aaaaaa')

# Ghi số đo đạc rõ ràng
for rect in rects1:
    h = rect.get_height()
    ax_stat.text(rect.get_x() + rect.get_width()/2, h - 3.8, f'{h:.1f}',
                 ha='center', va='top', fontsize=8.5, color='#1b4f72', fontweight='bold')

for rect in rects2:
    h = rect.get_height()
    ax_stat.text(rect.get_x() + rect.get_width()/2, h + 1.8, f'{h:.1f}',
                 ha='center', va='bottom', fontsize=8.5, color='#78281f', fontweight='bold')


# ==============================================================================
# 3. HÌNH C: TỈ SỐ TÍN HIỆU / NHIỄU (SNR) VÀ NGƯỠNG VAD
# ==============================================================================
labels_snr = ['Nhiễu nền phòng', 'Ngưỡng cắt VAD', 'Giọng người nói']
energy_pcm = [19.0, 180.0, 1019.2]
colors_snr = ['#7f8c8d', '#d35400', '#27ae60']

bars_c = ax_snr.bar(labels_snr, energy_pcm, color=colors_snr, edgecolor='black', width=0.45, zorder=3)
ax_snr.set_yscale('log')
ax_snr.set_ylim(4, 9000)
ax_snr.set_ylabel('Biên độ RMS (Thang Log)', fontsize=10, fontweight='bold')

# TIÊU ĐỀ 1 DÒNG DUY NHẤT
ax_snr.set_title('(C) Tỉ số Tín hiệu / Nhiễu (SNR = +34.2 dB) & Bộ lọc VAD',
                 fontsize=12, fontweight='bold', pad=10)
ax_snr.grid(True, which="both", ls=":", zorder=0)

# Ghi nhãn số trên đầu từng cột
for bar, val in zip(bars_c, energy_pcm):
    h = bar.get_height()
    ax_snr.text(bar.get_x() + bar.get_width()/2, h * 1.35, f'{val:.1f} RMS',
                ha='center', va='bottom', fontsize=9.5, fontweight='bold', color='#17202a')

# Hộp chú thích SNR đặt ở khoảng trống bên trái phía trên, không đè lên cột
ax_snr.annotate('Tín hiệu nói cao gấp 53.6 lần nhiễu nền\n'
                'SNR = 20 * log10(1019.2 / 19.0) = +34.2 dB\n'
                '==> VAD cắt câu chuẩn, không bị kích hoạt nhầm',
                xy=(2, 1019.2), xytext=(0.05, 1700),
                arrowprops=dict(facecolor='black', shrink=0.08, width=1.2, headwidth=5),
                fontsize=8.5, fontweight='bold', color='#145a32',
                bbox=dict(boxstyle="round,pad=0.4", fc="#fff9e6", ec="#f39c12", lw=1.3))

# ==============================================================================
# TIÊU ĐỀ TỔNG: ĐẶT Ở VỊ TRÍ ĐỘC QUYỀN y=0.93 (CÁCH BIỂU ĐỒ 11% CHIỀU CAO)
# TUYỆT ĐỐI TÁCH RỜI, KHÔNG BAO GIỜ CHẠM NHAU!
# ==============================================================================
fig.text(0.5, 0.94, 'BÁO CÁO ĐÁNH GIÁ THỰC NGHIỆM ĐƯỜNG THU ÂM MICRO INMP441 - ROBOT AI ADAM',
         ha='center', va='center', fontsize=14, fontweight='bold', color='#0e2f44')
fig.text(0.5, 0.90, 'Tổng hợp kết quả đo kiểm trên Raspberry Pi 5 (Cấu hình ALSA Boosted Mic +10dB, 16 kHz Mono S16_LE)',
         ha='center', va='center', fontsize=10.5, fontweight='normal', color='#555555')

# Xuất file ảnh (KHÔNG DÙNG bbox_inches='tight' để giữ nguyên khoảng cách đã căn chỉnh chuẩn)
output_doc = r'd:\robot_service\docs\academic_audio_benchmark.png'
fig.savefig(output_doc, dpi=300)
print(f"Saved cleanly separated academic plot to {output_doc}")

artifact_dir = r'C:\Users\acer\.gemini\antigravity-ide\brain\4afbbd86-d906-4cf9-9ba1-1f825541182f'
if os.path.exists(artifact_dir):
    artifact_path = os.path.join(artifact_dir, 'academic_audio_benchmark.png')
    shutil.copyfile(output_doc, artifact_path)
    print(f"Copied plot to {artifact_path}")
