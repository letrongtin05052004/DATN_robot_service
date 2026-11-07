#!/usr/bin/env python3
"""
Tạo bản đồ tĩnh 2D chuẩn xác tuyệt đối (Ground Truth Static Map) cho Tầng 3 Nhà X - Khoa Cơ Khí (IUH).
Vẽ trực tiếp từ kích thước hình học chuẩn xác của toà nhà (Hành lang 1.5m khép kín, cửa đóng kín 100%).
Không bị méo mó, không trượt bánh, khớp 100% với mô hình 3D trong Gazebo và toạ độ Nav2.
"""

import os
import numpy as np
from PIL import Image, ImageDraw


def main():
    resolution = 0.05  # 5cm / pixel (Chuẩn Nav2)
    # Toà nhà 34m x 31m, căn giữa map có viền đệm 3m mỗi bên: 40m x 36m
    map_width_m = 40.0
    map_height_m = 36.0

    width_px = int(map_width_m / resolution)    # 800 px
    height_px = int(map_height_m / resolution)  # 720 px

    # Gốc toạ độ thế giới (0, 0) ở chính giữa toà nhà
    origin_x = -map_width_m / 2.0   # -20.0 m
    origin_y = -map_height_m / 2.0  # -18.0 m

    # 205: Unknown (Màu xám chưa khám phá bên ngoài và trong phòng đóng kín)
    # 254: Free Space (Màu trắng lối đi hành lang)
    # 0: Occupied (Màu đen các bức tường và cánh cửa)
    img_arr = np.full((height_px, width_px), 205, dtype=np.uint8)
    img = Image.fromarray(img_arr, mode='L')
    draw = ImageDraw.Draw(img)

    def world_to_pixel(wx, wy):
        px = int((wx - origin_x) / resolution)
        py = int((height_px - 1) - (wy - origin_y) / resolution)
        return px, py

    def draw_box(wx, wy, sx, sy, fill_val):
        # wx, wy: tâm hộp; sx, sy: kích thước hộp
        p1 = world_to_pixel(wx - sx/2, wy - sy/2)
        p2 = world_to_pixel(wx + sx/2, wy + sy/2)
        x_min, x_max = min(p1[0], p2[0]), max(p1[0], p2[0])
        y_min, y_max = min(p1[1], p2[1]), max(p1[1], p2[1])
        draw.rectangle([x_min, y_min, x_max, y_max], fill=fill_val)

    # 1. Vẽ toàn bộ lòng 4 hành lang khép kín (FREE SPACE = 254)
    # Toạ độ các hành lang sau khi đã dời tâm OX=+8.0, OY=+10.5:
    # - Hành lang Bắc: Y = 10.5m, rộng 1.5m (Y: 9.75 đến 11.25), X từ -11.5 đến 11.5
    draw_box(0.0, 10.5, 23.0, 1.5, fill_val=254)

    # - Hành lang Tây: X = -10.75m, rộng 1.5m (X: -11.5 đến -10.0), Y từ -14.75 đến 11.25
    draw_box(-10.75, -1.75, 1.5, 26.0, fill_val=254)

    # - Hành lang Đông: X = +10.75m, rộng 1.5m (X: 10.0 đến 11.5), Y từ -14.75 đến 11.25
    draw_box(10.75, -1.75, 1.5, 26.0, fill_val=254)

    # - Hành lang Nam (Ban công): Y = -14.0m, rộng 1.5m (Y: -14.75 đến -13.25), X từ -11.5 đến 11.5
    draw_box(0.0, -14.0, 23.0, 1.5, fill_val=254)

    # 2. Vẽ tất cả các bức tường bao quanh và cửa đóng kín (OCCUPIED = 0)
    T = 0.15 # Độ dày tường
    
    # --- Mép ngoài cùng của 4 hành lang (Tường bao) ---
    # Tường Bắc của Hành lang Bắc: Y = 11.25 + T/2 = 11.325 (chính là mép phân cách dãy BCN)
    draw_box(0.0, 11.25, 23.0 + 2*T, T, fill_val=0)

    # Tường Tây của Hành lang Tây: X = -11.5 - T/2 = -11.575 (chính là mép phân cách dãy phòng Tây)
    draw_box(-11.5, -1.75, T, 26.0 + 2*T, fill_val=0)

    # Tường Đông của Hành lang Đông: X = 11.5 + T/2 = 11.575 (chính là mép phân cách dãy phòng Đông)
    draw_box(11.5, -1.75, T, 26.0 + 2*T, fill_val=0)

    # Lan can Nam của Ban công: Y = -14.75 - T/2 = -14.825
    draw_box(0.0, -14.75, 23.0 + 2*T, T, fill_val=0)

    # --- Mép trong của 4 hành lang (Bao quanh khối phòng ở giữa) ---
    # Khối giữa từ X: -10.0 đến +10.0 (rộng 20m), Y: -13.25 đến +9.75 (dài 23m)
    # Tường Bắc khối giữa: Y = 9.75
    draw_box(0.0, 9.75, 20.0, T, fill_val=0)
    # Tường Tây khối giữa: X = -10.0
    draw_box(-10.0, -1.75, T, 23.0, fill_val=0)
    # Tường Đông khối giữa: X = 10.0
    draw_box(10.0, -1.75, T, 23.0, fill_val=0)
    # Tường Nam khối giữa: Y = -13.25
    draw_box(0.0, -13.25, 20.0, T, fill_val=0)

    # Lưu file PGM và YAML
    maps_dir = "/home/tinle/DATN/robot_service/ROS2/maps"
    pkg_maps_dir = "/home/tinle/DATN/robot_service/ROS2/src/adam_bringup/maps"
    os.makedirs(maps_dir, exist_ok=True)
    os.makedirs(pkg_maps_dir, exist_ok=True)

    pgm_path = os.path.join(maps_dir, "iuh_x03_map.pgm")
    yaml_path = os.path.join(maps_dir, "iuh_x03_map.yaml")

    img.save(pgm_path)
    print(f"Đã tạo file PGM bản đồ chuẩn: {pgm_path} ({width_px}x{height_px})")

    yaml_content = f"""image: iuh_x03_map.pgm
mode: trinary
resolution: {resolution:.3f}
origin: [{origin_x:.3f}, {origin_y:.3f}, 0.0]
negate: 0
occupied_thresh: 0.65
free_thresh: 0.196
"""
    with open(yaml_path, "w") as f:
        f.write(yaml_content)
    print(f"Đã tạo file YAML: {yaml_path}")

    # Đồng bộ sang các file cho package và file adam_map
    import shutil
    shutil.copy(pgm_path, os.path.join(pkg_maps_dir, "iuh_x03_map.pgm"))
    shutil.copy(yaml_path, os.path.join(pkg_maps_dir, "iuh_x03_map.yaml"))

    shutil.copy(pgm_path, os.path.join(maps_dir, "adam_map.pgm"))
    shutil.copy(pgm_path, os.path.join(pkg_maps_dir, "adam_map.pgm"))

    adam_yaml = yaml_content.replace("iuh_x03_map.pgm", "adam_map.pgm")
    with open(os.path.join(maps_dir, "adam_map.yaml"), "w") as f:
        f.write(adam_yaml)
    with open(os.path.join(pkg_maps_dir, "adam_map.yaml"), "w") as f:
        f.write(adam_yaml)

    print(">>> THÀNH CÔNG: Bản đồ tĩnh 2D Tầng 3 Nhà X IUH đã sẵn sàng 100%! <<<")


if __name__ == "__main__":
    main()
