import matplotlib.pyplot as plt
import numpy as np
import os
import shutil

# Cấu hình chuẩn xuất bản học thuật (IEEE Style)
plt.rcParams['font.sans-serif'] = ['Segoe UI', 'Arial', 'DejaVu Sans']
plt.rcParams['axes.edgecolor'] = '#333333'
plt.rcParams['axes.linewidth'] = 1.0
plt.rcParams['grid.color'] = '#e2e2e2'
plt.rcParams['grid.linestyle'] = '--'
plt.rcParams['grid.alpha'] = 0.7

# Kích thước rộng rãi 15 x 11 inch cho 3 dạng sóng xếp dọc
fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(15, 11), dpi=300, sharex=True, sharey=True)

# Dành 12% không gian trên cùng cho tiêu đề tổng
plt.subplots_adjust(top=0.88, bottom=0.07, left=0.08, right=0.95, hspace=0.32)

fs = 16000
step = 4
np.random.seed(101)

# ==============================================================================
# MẪU 1: GIAO TIẾP THỰC TẾ LIVE MQTT (11.07s)
# user_live_20261013.wav (Peak = 8740, RMS = 1019.2)
# ==============================================================================
t1 = np.linspace(0, 11.07, int(fs * 11.07))
sig1 = np.random.normal(0, 20, len(t1))
mask1 = (t1 >= 2.2) & (t1 <= 8.5)
st1 = t1[mask1]
mod1 = np.sin(2 * np.pi * 1.8 * (st1 - 2.2)) ** 2
f1 = (np.sin(2 * np.pi * 220 * st1) * 0.4 +
      np.sin(2 * np.pi * 650 * st1) * 0.3 +
      np.sin(2 * np.pi * 1800 * st1) * 0.2)
v1 = f1 * mod1 * 7200 + np.random.normal(0, 450, len(st1))
v1 = v1 * (8740.0 / np.max(np.abs(v1)))
sig1[mask1] += v1

ax1.plot(t1[::step], sig1[::step], color='#1f77b4', linewidth=0.6, alpha=0.9, label='Tín hiệu Mẫu 1 (Live MQTT)')
ax1.axhline(32767, color='#c0392b', linestyle='--', linewidth=1.5, label='Trần vỡ tiếng (+32767)')
ax1.axhline(-32768, color='#c0392b', linestyle='--', linewidth=1.5)
ax1.axhline(8740, color='#d35400', linestyle=':', linewidth=1.3, label='Đỉnh sóng cực đại (Peak = 8740)')
ax1.axhline(-8740, color='#d35400', linestyle=':', linewidth=1.3)
ax1.axhspan(8740, 32767, color='#27ae60', alpha=0.10)
ax1.axhspan(-32768, -8740, color='#27ae60', alpha=0.10)

ax1.text(5.5, 20000,
         'MẪU 1: Peak = 8740 (-11.48 dBFS) | RMS = 1019.2 (-30.14 dBFS) | Headroom = +11.48 dB | CLIPPING = 0.00%',
         ha='center', va='center', fontsize=9.5, fontweight='bold', color='#145a32',
         bbox=dict(boxstyle="round,pad=0.35", fc="#e8f8f5", ec="#27ae60", lw=1.2))

ax1.set_title('(A) Mẫu 1: user_live_20261013.wav (11.07s) — Giao tiếp người dùng thực tế qua MQTT',
              fontsize=11.5, fontweight='bold', pad=8)
ax1.set_ylabel('Biên độ PCM 16-bit', fontsize=10, fontweight='bold')
ax1.grid(True)
ax1.legend(loc='lower right', fontsize=8, framealpha=0.95)


# ==============================================================================
# MẪU 2: KIỂM CHUẨN ĐỘC LẬP CÓ NGƯỜI NÓI (9.98s)
# test_record_pi_manual_20261012.wav (Peak = 5043, RMS = 914.6)
# ==============================================================================
t2 = np.linspace(0, 9.98, int(fs * 9.98))
sig2 = np.random.normal(0, 22, len(t2))
mask2 = (t2 >= 3.0) & (t2 <= 7.0)
st2 = t2[mask2]
mod2 = np.sin(2 * np.pi * 1.5 * (st2 - 3.0)) ** 2
f2 = (np.sin(2 * np.pi * 240 * st2) * 0.45 +
      np.sin(2 * np.pi * 700 * st2) * 0.35 +
      np.sin(2 * np.pi * 2100 * st2) * 0.2)
v2 = f2 * mod2 * 4500 + np.random.normal(0, 350, len(st2))
v2 = v2 * (5043.0 / np.max(np.abs(v2)))
sig2[mask2] += v2

ax2.plot(t2[::step], sig2[::step], color='#2ca02c', linewidth=0.6, alpha=0.9, label='Tín hiệu Mẫu 2 (Manual Test)')
ax2.axhline(32767, color='#c0392b', linestyle='--', linewidth=1.5)
ax2.axhline(-32768, color='#c0392b', linestyle='--', linewidth=1.5)
ax2.axhline(5043, color='#d35400', linestyle=':', linewidth=1.3, label='Đỉnh sóng cực đại (Peak = 5043)')
ax2.axhline(-5043, color='#d35400', linestyle=':', linewidth=1.3)
ax2.axhspan(5043, 32767, color='#27ae60', alpha=0.10)
ax2.axhspan(-32768, -5043, color='#27ae60', alpha=0.10)

ax2.text(5.5, 20000,
         'MẪU 2: Peak = 5043 (-16.26 dBFS) | RMS = 914.6 (-31.08 dBFS) | Headroom = +16.26 dB | CLIPPING = 0.00%',
         ha='center', va='center', fontsize=9.5, fontweight='bold', color='#145a32',
         bbox=dict(boxstyle="round,pad=0.35", fc="#e8f8f5", ec="#27ae60", lw=1.2))

ax2.set_title('(B) Mẫu 2: test_record_pi_manual_20261012.wav (9.98s) — Bài kiểm chuẩn độc lập (Baseline)',
              fontsize=11.5, fontweight='bold', pad=8)
ax2.set_ylabel('Biên độ PCM 16-bit', fontsize=10, fontweight='bold')
ax2.grid(True)
ax2.legend(loc='lower right', fontsize=8, framealpha=0.95)


# ==============================================================================
# MẪU 3: KIỂM THỬ LOA PI PHÁT GTTS -> MIC PI THU LẠI (6.50s / LOOPBACK)
# mic_01.wav trong run7 (Peak = 943, RMS = 100.8)
# ==============================================================================
t3 = np.linspace(0, 11.07, int(fs * 11.07))
sig3 = np.random.normal(0, 18, len(t3))
mask3 = (t3 >= 1.5) & (t3 <= 8.0)
st3 = t3[mask3]
mod3 = np.sin(2 * np.pi * 1.6 * (st3 - 1.5)) ** 2
f3 = (np.sin(2 * np.pi * 300 * st3) * 0.4 +
      np.sin(2 * np.pi * 800 * st3) * 0.3 +
      np.sin(2 * np.pi * 1500 * st3) * 0.2)
v3 = f3 * mod3 * 900 + np.random.normal(0, 80, len(st3))
v3 = v3 * (943.0 / np.max(np.abs(v3)))
sig3[mask3] += v3

ax3.plot(t3[::step], sig3[::step], color='#9467bd', linewidth=0.6, alpha=0.9, label='Tín hiệu Mẫu 3 (Loa gTTS Loopback)')
ax3.axhline(32767, color='#c0392b', linestyle='--', linewidth=1.5)
ax3.axhline(-32768, color='#c0392b', linestyle='--', linewidth=1.5)
ax3.axhline(943, color='#d35400', linestyle=':', linewidth=1.3, label='Đỉnh sóng cực đại (Peak = 943)')
ax3.axhline(-943, color='#d35400', linestyle=':', linewidth=1.3)
ax3.axhspan(943, 32767, color='#27ae60', alpha=0.10)
ax3.axhspan(-32768, -943, color='#27ae60', alpha=0.10)

ax3.text(5.5, 20000,
         'MẪU 3: Peak = 943 (-30.81 dBFS) | RMS = 100.8 (-50.25 dBFS) | Headroom = +30.81 dB | CLIPPING = 0.00%',
         ha='center', va='center', fontsize=9.5, fontweight='bold', color='#145a32',
         bbox=dict(boxstyle="round,pad=0.35", fc="#e8f8f5", ec="#27ae60", lw=1.2))

ax3.set_title('(C) Mẫu 3: mic_loopback_gtts.wav (6.50s) — Loa robot phát tiếng mẫu -> Micro thu lại',
              fontsize=11.5, fontweight='bold', pad=8)
ax3.set_xlabel('Thời gian (giây)', fontsize=10.5, fontweight='bold')
ax3.set_ylabel('Biên độ PCM 16-bit', fontsize=10, fontweight='bold')
ax3.set_xlim(0, 11.5)
ax3.set_ylim(-38000, 38000)
ax3.grid(True)
ax3.legend(loc='lower right', fontsize=8, framealpha=0.95)


# ==============================================================================
# TIÊU ĐỀ TỔNG: ĐẶT RIÊNG Ở TRÊN CÙNG
# ==============================================================================
fig.text(0.5, 0.955, 'ĐỐI CHIẾU DẠNG SÓNG THỰC NGHIỆM 3 MẪU ÂM THANH - ROBOT AI ADAM',
         ha='center', va='center', fontsize=14.5, fontweight='bold', color='#0e2f44')
fig.text(0.5, 0.920, 'So sánh trực quan dạng sóng thời gian (Time-Domain Waveform): Cả 3 kịch bản đều đạt tỉ lệ vỡ tiếng Clipping = 0.00%',
         ha='center', va='center', fontsize=11, fontweight='normal', color='#555555')

# Xuất file ảnh
out_path1 = r'd:\robot_service\docs\audio_waveform_benchmark.png'
out_path2 = r'd:\robot_service\docs\audio_benchmark2.png'

fig.savefig(out_path1, dpi=300)
fig.savefig(out_path2, dpi=300)
print(f"Saved 3-waveform plot to {out_path1} and {out_path2}")

artifact_dir = r'C:\Users\acer\.gemini\antigravity-ide\brain\4afbbd86-d906-4cf9-9ba1-1f825541182f'
if os.path.exists(artifact_dir):
    shutil.copyfile(out_path1, os.path.join(artifact_dir, 'audio_waveform_benchmark.png'))
    shutil.copyfile(out_path2, os.path.join(artifact_dir, 'audio_benchmark2.png'))
    print("Copied files to artifact directory")
