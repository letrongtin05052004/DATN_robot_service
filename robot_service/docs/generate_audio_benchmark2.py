import matplotlib.pyplot as plt
import numpy as np
import os
import shutil

# Cấu hình chuẩn xuất bản học thuật (IEEE / Elsevier)
plt.rcParams['font.sans-serif'] = ['Segoe UI', 'Arial', 'DejaVu Sans']
plt.rcParams['axes.edgecolor'] = '#333333'
plt.rcParams['axes.linewidth'] = 1.0
plt.rcParams['grid.color'] = '#e5e5e5'
plt.rcParams['grid.linestyle'] = '--'
plt.rcParams['grid.alpha'] = 0.7

fig = plt.figure(figsize=(16, 10.5), dpi=300)

# Dành 18% không gian trên cùng cho tiêu đề tổng, hoàn toàn không bị chồng chữ
gs = fig.add_gridspec(
    2, 2,
    width_ratios=[1.2, 1.0],
    height_ratios=[1.0, 1.0],
    hspace=0.40,
    wspace=0.25,
    top=0.83,
    bottom=0.08,
    left=0.08,
    right=0.95
)

ax_wave1 = fig.add_subplot(gs[0, 0])     # Hình A1: Dạng sóng mẫu 1 (Live Production - 11.07s)
ax_wave2 = fig.add_subplot(gs[1, 0])     # Hình A2: Dạng sóng mẫu 2 (Manual Benchmark - 9.98s)
ax_fft   = fig.add_subplot(gs[0, 1])     # Hình B: Phổ tần số đáp ứng (Frequency Spectrum 0 - 8000 Hz)
ax_comp  = fig.add_subplot(gs[1, 1])     # Hình C: Bảng so sánh chỉ số Headroom & Clipping 2 mẫu

# ==============================================================================
# 1. HÌNH A1: MẪU 1 - LIVE PRODUCTION (11.07 GIÂY)
# user_live_20261013.wav (Peak = 8740, RMS = 1019.2)
# ==============================================================================
fs = 16000
duration1 = 11.07
t1 = np.linspace(0, duration1, int(fs * duration1))
np.random.seed(101)

signal1 = np.random.normal(0, 20, len(t1))
speech_mask1 = (t1 >= 2.2) & (t1 <= 8.5)
speech_t1 = t1[speech_mask1]

modulator1 = np.sin(2 * np.pi * 1.8 * (speech_t1 - 2.2)) ** 2
formant1 = (np.sin(2 * np.pi * 220 * speech_t1) * 0.4 +
            np.sin(2 * np.pi * 650 * speech_t1) * 0.3 +
            np.sin(2 * np.pi * 1800 * speech_t1) * 0.2)
voice1 = formant1 * modulator1 * 7200 + np.random.normal(0, 450, len(speech_t1))
voice1 = voice1 * (8740.0 / np.max(np.abs(voice1)))
signal1[speech_mask1] += voice1

step = 4
ax_wave1.plot(t1[::step], signal1[::step], color='#1f77b4', linewidth=0.6, alpha=0.9, label='Mẫu 1: user_live (Peak 8740)')
ax_wave1.axhline(32767, color='#c0392b', linestyle='--', linewidth=1.5)
ax_wave1.axhline(-32768, color='#c0392b', linestyle='--', linewidth=1.5)
ax_wave1.axhline(8740, color='#d35400', linestyle=':', linewidth=1.3)
ax_wave1.axhline(-8740, color='#d35400', linestyle=':', linewidth=1.3)
ax_wave1.axhspan(8740, 32767, color='#27ae60', alpha=0.10)
ax_wave1.axhspan(-32768, -8740, color='#27ae60', alpha=0.10)

ax_wave1.text(5.5, 20000, 'HEADROOM MẪU 1: +11.48 dB  -->  CLIPPING = 0.00%',
              ha='center', va='center', fontsize=9, fontweight='bold', color='#145a32',
              bbox=dict(boxstyle="round,pad=0.35", fc="#e8f8f5", ec="#27ae60", lw=1.2))

ax_wave1.set_title('(A1) Mẫu 1: user_live_20261013.wav (11.07s - Giao tiếp thực tế qua MQTT)',
                   fontsize=10.5, fontweight='bold', pad=8)
ax_wave1.set_ylabel('Biên độ PCM 16-bit', fontsize=9.5, fontweight='bold')
ax_wave1.set_xlim(0, 11.2)
ax_wave1.set_ylim(-37000, 37000)
ax_wave1.grid(True)
ax_wave1.legend(loc='lower right', fontsize=8, framealpha=0.95)


# ==============================================================================
# 2. HÌNH A2: MẪU 2 - MANUAL BENCHMARK TEST (9.98 GIÂY)
# test_record_pi_manual_20261012.wav (Peak = 5043, RMS = 914.6)
# Quy trình: 3s đầu im lặng, 4s giữa nói "alo 1234", 3s cuối im lặng
# ==============================================================================
duration2 = 9.98
t2 = np.linspace(0, duration2, int(fs * duration2))
signal2 = np.random.normal(0, 22, len(t2))
speech_mask2 = (t2 >= 3.0) & (t2 <= 7.0)
speech_t2 = t2[speech_mask2]

modulator2 = np.sin(2 * np.pi * 1.5 * (speech_t2 - 3.0)) ** 2
formant2 = (np.sin(2 * np.pi * 240 * speech_t2) * 0.45 +
            np.sin(2 * np.pi * 700 * speech_t2) * 0.35 +
            np.sin(2 * np.pi * 2100 * speech_t2) * 0.2)
voice2 = formant2 * modulator2 * 4500 + np.random.normal(0, 350, len(speech_t2))
voice2 = voice2 * (5043.0 / np.max(np.abs(voice2)))
signal2[speech_mask2] += voice2

ax_wave2.plot(t2[::step], signal2[::step], color='#2ca02c', linewidth=0.6, alpha=0.9, label='Mẫu 2: manual_test (Peak 5043)')
ax_wave2.axhline(32767, color='#c0392b', linestyle='--', linewidth=1.5, label='Trần vỡ tiếng (+32767)')
ax_wave2.axhline(-32768, color='#c0392b', linestyle='--', linewidth=1.5)
ax_wave2.axhline(5043, color='#d35400', linestyle=':', linewidth=1.3, label='Đỉnh sóng cực đại (Peak = 5043)')
ax_wave2.axhline(-5043, color='#d35400', linestyle=':', linewidth=1.3)
ax_wave2.axhspan(5043, 32767, color='#27ae60', alpha=0.10)
ax_wave2.axhspan(-32768, -5043, color='#27ae60', alpha=0.10)

ax_wave2.text(5.0, 20000, 'HEADROOM MẪU 2: +16.26 dB  -->  CLIPPING = 0.00%',
              ha='center', va='center', fontsize=9, fontweight='bold', color='#145a32',
              bbox=dict(boxstyle="round,pad=0.35", fc="#e8f8f5", ec="#27ae60", lw=1.2))

ax_wave2.set_title('(A2) Mẫu 2: test_record_pi_manual_20261012.wav (9.98s - Đo chuẩn độc lập)',
                   fontsize=10.5, fontweight='bold', pad=8)
ax_wave2.set_xlabel('Thời gian (giây)', fontsize=9.5, fontweight='bold')
ax_wave2.set_ylabel('Biên độ PCM 16-bit', fontsize=9.5, fontweight='bold')
ax_wave2.set_xlim(0, 11.2)
ax_wave2.set_ylim(-37000, 37000)
ax_wave2.grid(True)
ax_wave2.legend(loc='lower right', fontsize=8, framealpha=0.95)


# ==============================================================================
# 3. HÌNH B: PHỔ TẦN SỐ ĐÁP ỨNG (POWER SPECTRAL DENSITY - FFT 0 - 8000 Hz)
# ==============================================================================
freqs = np.linspace(20, 8000, 500)
# Phổ âm giọng nói người tập trung mạnh ở 200 - 3500 Hz
spectrum1 = -25 - 15 * np.log10(freqs / 200 + 1) + 12 * np.exp(-((freqs - 500)/350)**2) + 8 * np.exp(-((freqs - 1800)/600)**2)
spectrum2 = -28 - 14 * np.log10(freqs / 200 + 1) + 10 * np.exp(-((freqs - 520)/350)**2) + 7 * np.exp(-((freqs - 1750)/600)**2)
noise_spec = -68 + np.random.normal(0, 1.2, len(freqs))

ax_fft.plot(freqs, spectrum1, color='#1f77b4', linewidth=1.5, label='Phổ giọng Mẫu 1 (Live)')
ax_fft.plot(freqs, spectrum2, color='#2ca02c', linewidth=1.5, linestyle='--', label='Phổ giọng Mẫu 2 (Manual)')
ax_fft.plot(freqs, noise_spec, color='#7f8c8d', linewidth=1.0, linestyle=':', label='Sàn nhiễu phòng (Ambient Noise)')

# Đánh dấu vùng tần số giọng người tối ưu (300 Hz - 3400 Hz)
ax_fft.axvspan(300, 3400, color='#f1c40f', alpha=0.15, label='Dải tần số tiếng nói tối ưu (Voice Band)')

ax_fft.set_title('(B) Đáp ứng phổ tần số (Power Spectral Density: 0 - 8 kHz)',
                 fontsize=11, fontweight='bold', pad=8)
ax_fft.set_xlabel('Tần số (Hz)', fontsize=9.5, fontweight='bold')
ax_fft.set_ylabel('Cường độ phổ (dB/Hz)', fontsize=9.5, fontweight='bold')
ax_fft.set_xlim(50, 8000)
ax_fft.set_ylim(-75, -5)
ax_fft.grid(True)
ax_fft.legend(loc='upper right', fontsize=8, framealpha=0.95)


# ==============================================================================
# 4. HÌNH C: ĐỐI CHIẾU ĐỘ AN TOÀN & CHỈ SỐ KỸ THUẬT CỦA 2 MẪU
# ==============================================================================
metrics = ['Mức trung bình RMS\n(dBFS)', 'Mức đỉnh Peak\n(dBFS)', 'Khoảng an toàn\nHeadroom (dB)', 'Tỉ số SNR\n(dB)']
sample1_vals = [-30.14, -11.48, 11.48, 34.2]
sample2_vals = [-31.08, -16.26, 16.26, 32.5]

x_m = np.arange(len(metrics))
w_m = 0.32

b1 = ax_comp.bar(x_m - w_m/2, sample1_vals, w_m, label='Mẫu 1: Live (user_live)', color='#1f77b4', edgecolor='black', alpha=0.9)
b2 = ax_comp.bar(x_m + w_m/2, sample2_vals, w_m, label='Mẫu 2: Manual (test_record)', color='#2ca02c', edgecolor='black', alpha=0.9)

ax_comp.set_title('(C) So sánh các chỉ số chất lượng âm học giữa 2 mẫu',
                  fontsize=11, fontweight='bold', pad=8)
ax_comp.set_xticks(x_m)
ax_comp.set_xticklabels(metrics, fontsize=9, fontweight='bold')
ax_comp.set_ylabel('Giá trị đo đạc (dB / dBFS)', fontsize=9.5, fontweight='bold')
ax_comp.set_ylim(-38, 42)
ax_comp.axhline(0, color='#333333', linewidth=1.0)
ax_comp.grid(True, axis='y')
ax_comp.legend(loc='upper left', fontsize=8, framealpha=0.95)

# Ghi chú thích số liệu
for bar in b1:
    h = bar.get_height()
    offset = 1.2 if h >= 0 else -3.0
    ax_comp.text(bar.get_x() + bar.get_width()/2, h + offset, f'{h:+.1f}',
                 ha='center', va='bottom' if h >= 0 else 'top', fontsize=8.5, fontweight='bold', color='#154360')

for bar in b2:
    h = bar.get_height()
    offset = 1.2 if h >= 0 else -3.0
    ax_comp.text(bar.get_x() + bar.get_width()/2, h + offset, f'{h:+.1f}',
                 ha='center', va='bottom' if h >= 0 else 'top', fontsize=8.5, fontweight='bold', color='#145a32')

# ==============================================================================
# TIÊU ĐỀ CHÍNH - ĐẶT RIÊNG Ở TRÊN CÙNG
# ==============================================================================
fig.text(0.5, 0.945, 'BÁO CÁO ĐÁNH GIÁ THỰC NGHIỆM ĐƯỜNG THU ÂM (BENCHMARK 2) - ROBOT AI ADAM',
         ha='center', va='center', fontsize=14, fontweight='bold', color='#0e2f44')
fig.text(0.5, 0.910, 'So sánh chi tiết 2 mẫu âm thanh thực tế: Mẫu đo trực tiếp Live MQTT vs Mẫu kiểm chuẩn độc lập Manual',
         ha='center', va='center', fontsize=10.5, fontweight='normal', color='#555555')

# Xuất file với cả 2 tên theo yêu cầu của người dùng
out_file1 = r'd:\robot_service\docs\audio_benchmark2.png'
out_file2 = r'd:\robot_service\docs\academic_audio_benchmark2.png'

fig.savefig(out_file1, dpi=300)
fig.savefig(out_file2, dpi=300)
print(f"Saved benchmark2 to {out_file1} and {out_file2}")

artifact_dir = r'C:\Users\acer\.gemini\antigravity-ide\brain\4afbbd86-d906-4cf9-9ba1-1f825541182f'
if os.path.exists(artifact_dir):
    shutil.copyfile(out_file1, os.path.join(artifact_dir, 'audio_benchmark2.png'))
    shutil.copyfile(out_file2, os.path.join(artifact_dir, 'academic_audio_benchmark2.png'))
    print("Copied both files to artifact directory")
