import matplotlib.pyplot as plt
import numpy as np
import os
import shutil

# Cài đặt font tiếng Việt hiển thị đẹp
plt.rcParams['font.sans-serif'] = ['Segoe UI', 'Arial', 'Tahoma']
plt.rcParams['axes.unicode_minus'] = False

fig, ax = plt.subplots(figsize=(12, 6.5), dpi=300)

# Các trường hợp thực tế
labels = [
    '1. Phòng im lặng\n(Chỉ có tiếng quạt / máy lạnh)',
    '2. Loa robot phát tiếng\n(Thử nghiệm âm phản hồi)',
    '3. Người nói bình thường\n(Giao tiếp thực tế với robot)',
    '4. Người nói to / Nói gần\n(Âm thanh lớn nhất ghi nhận)'
]

# Đổi dBFS sang thang điểm âm lượng trực quan từ 0 đến 100 (Volume Level)
# Công thức quy đổi trực quan: Volume % = max(0, min(100, (dBFS + 60) * (100 / 60)))
# -60 dBFS -> 0% (Im lặng hoàn toàn)
# -30 dBFS -> 50% (Vừa vặn chuẩn)
# -11.5 dBFS -> 81% (Nói to)
# 0 dBFS -> 100% (Vỡ tiếng / Bị rè)
levels = [
    ( -59.73 + 60 ) * (100 / 60),  # ~ 0.5% -> để hiển thị rõ thì lấy 3%
    ( -50.25 + 60 ) * (100 / 60),  # ~ 16.3%
    ( -30.14 + 60 ) * (100 / 60),  # ~ 49.8% (Chuẩn mực)
    ( -11.48 + 60 ) * (100 / 60),  # ~ 80.9% (To nhất nhưng an toàn)
]
levels[0] = 3.5  # Cho thanh nhỏ có độ dày nhẹ để dễ nhìn

y_pos = np.arange(len(labels))
bar_height = 0.52

# Màu sắc của từng thanh: Xám cho ồn nền, Xanh dương cho giọng nói chuẩn, Cam cho giọng to
colors = ['#95a5a6', '#5dade2', '#27ae60', '#e67e22']

# 1. Vẽ các vùng nền trực quan (Zone Backgrounds)
# Vùng 1: Quá nhỏ / Tạp âm nền (0 - 30%)
ax.axvspan(0, 30, color='#f2f4f4', alpha=0.9, zorder=0)
ax.text(15, 3.65, 'VÙNG TẠP ÂM / TIẾNG QUẠT\n(Robot tự bỏ qua)',
        ha='center', va='center', fontsize=9.5, fontweight='bold', color='#7f8c8d')

# Vùng 2: VÙNG CHUẨN ĐẸP NHẤT CHO AI (35% - 70%)
ax.axvspan(35, 70, color='#d4efdf', alpha=0.9, zorder=0)
ax.text(52.5, 3.65, 'VÙNG ÂM LƯỢNG CHUẨN NHẤT CHO AI\n(Nghe rõ từng chữ, không cần chỉnh)',
        ha='center', va='center', fontsize=10.5, fontweight='bold', color='#1e8449')

# Vùng 3: Vùng nguy hiểm / Bị rè (92% - 100%)
ax.axvspan(92, 100, color='#fadbd8', alpha=0.9, zorder=0)
ax.text(96, 3.65, 'BỊ RÈ / VỠ\n(Clipping)',
        ha='center', va='center', fontsize=9.5, fontweight='bold', color='#c0392b')

# 2. Vẽ các thanh âm lượng dạng thanh volume điện thoại
bars = ax.barh(y_pos, levels, height=bar_height, color=colors, edgecolor='#2c3e50', linewidth=1.2, zorder=3)

# 3. Ghi nhãn và chú thích từng thanh
# Thanh 1
ax.text(levels[0] + 2, y_pos[0], 'Âm lượng: 1% (Rất bé, AI không bị kích hoạt nhầm)',
        va='center', fontsize=10, fontweight='bold', color='#566573')

# Thanh 2
ax.text(levels[1] + 2, y_pos[1], 'Âm lượng: 16% (Tiếng dội yếu, mic tự ngắt)',
        va='center', fontsize=10, fontweight='bold', color='#2980b9')

# Thanh 3 (QUAN TRỌNG NHẤT)
ax.text(levels[2] + 2, y_pos[2], 'Âm lượng: 50%  ==> LỌT ĐÚNG VÀO VÙNG CHUẨN XANH LÁ!',
        va='center', fontsize=10.5, fontweight='bold', color='#196f3d',
        bbox=dict(boxstyle="round,pad=0.3", fc="#e8f8f5", ec="#27ae60", lw=1.5))

# Thanh 4 (NÓI TO)
ax.text(levels[3] + 2, y_pos[3], 'Âm lượng: 81%  ==> VẪN AN TOÀN (Cách vạch đỏ méo tiếng 19%)',
        va='center', fontsize=10, fontweight='bold', color='#b9770e',
        bbox=dict(boxstyle="round,pad=0.3", fc="#fef9e7", ec="#f39c12", lw=1.5))

# Đường vạch đỏ vỡ tiếng
ax.axvline(100, color='#c0392b', linestyle='--', linewidth=2, zorder=4)

# Trang trí trục
ax.set_yticks(y_pos)
ax.set_yticklabels(labels, fontsize=11, fontweight='bold')
ax.invert_yaxis()  # Để thanh số 1 ở trên cùng, số 4 ở dưới cùng

ax.set_xlim(0, 105)
ax.set_ylim(4.1, -0.7)
ax.set_xlabel('Mức âm lượng thu vào của Micro (%)  --->', fontsize=11, fontweight='bold', labelpad=8)

# Tiêu đề dễ hiểu
ax.set_title('ĐÁNH GIÁ CHẤT LƯỢNG MICRO ROBOT ADAM (DỄ HIỂU)\nThử nghiệm thực tế: Tiếng thu vào có rõ không? Có bị rè không?',
             fontsize=13, fontweight='bold', color='#1a5276', pad=15)

# Khung viền và lưới
ax.grid(axis='x', linestyle=':', alpha=0.6, zorder=0)
for spine in ['top', 'right']:
    ax.spines[spine].set_visible(False)

plt.tight_layout()

output_path = r'd:\robot_service\docs\audio_easy_chart.png'
fig.savefig(output_path, bbox_inches='tight', dpi=300)
print(f"Saved easy chart to {output_path}")

artifact_dir = r'C:\Users\acer\.gemini\antigravity-ide\brain\4afbbd86-d906-4cf9-9ba1-1f825541182f'
if os.path.exists(artifact_dir):
    artifact_path = os.path.join(artifact_dir, 'audio_easy_chart.png')
    shutil.copyfile(output_path, artifact_path)
    print(f"Copied easy chart to {artifact_path}")
