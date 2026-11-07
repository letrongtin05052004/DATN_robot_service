#!/usr/bin/env python3
"""
Tạo mô hình 3D chuẩn xác Tầng 3 Nhà X - Khoa Cơ Khí (IUH) cho Gazebo Harmonic.
TẤT CẢ CÁC PHÒNG ĐỀU CÓ CỬA ĐÓNG KÍN (Màu gỗ/cánh gián) - Giới hạn tuyệt đối Robot ADAM chỉ chạy trong hành lang 1.5m.
Toàn bộ toà nhà được đặt TÂM CHUẨN XÁC tại toạ độ (0, 0).
"""

def create_box_link(name, x, y, z, sx, sy, sz, r=0.55, g=0.55, b=0.58, a=1.0):
    OX = 8.0
    OY = 10.5
    px = x + OX
    py = y + OY
    return f"""
      <link name="{name}">
        <pose>{px:.3f} {py:.3f} {z:.3f} 0 0 0</pose>
        <collision name="col">
          <geometry><box><size>{sx:.3f} {sy:.3f} {sz:.3f}</size></box></geometry>
        </collision>
        <visual name="vis">
          <geometry><box><size>{sx:.3f} {sy:.3f} {sz:.3f}</size></box></geometry>
          <material>
            <ambient>{r} {g} {b} {a}</ambient>
            <diffuse>{r} {g} {b} {a}</diffuse>
          </material>
        </visual>
      </link>"""

def create_door_link(name, x, y, z, sx, sy, sz):
    # Màu cửa gỗ / cánh gián đậm (r=0.42, g=0.22, b=0.10) phân biệt rõ với tường
    return create_box_link(name, x, y, z, sx, sy, sz, r=0.42, g=0.22, b=0.10)

def main():
    H = 2.5     # Chiều cao tường 2.5m
    Z = H / 2   # Tâm tường ở Z = 1.25m
    T = 0.15    # Độ dày tường 0.15m
    links = []

    # =========================================================================
    # 1. HÀNH LANG BẮC: CẠNH BẮC (Dãy phòng Ban Chủ Nhiệm Khoa) - Y = 0.75m
    # Toàn bộ vách tường liên tục và 4 CỬA ĐÓNG KÍN ngăn robot vào phòng
    # =========================================================================
    links.append(create_box_link("wall_north_corr_1", -18.25, 0.75, Z, 2.5, T, H))     # [-19.5, -17.0]
    links.append(create_door_link("door_bcn_pho_b", -16.25, 0.75, Z, 1.5, T, H))       # CỬA X03.02B [-17.0, -15.5]
    links.append(create_box_link("wall_north_corr_2", -12.75, 0.75, Z, 5.5, T, H))     # [-15.5, -10.0]
    links.append(create_door_link("door_bcn_pho_a", -9.25, 0.75, Z, 1.5, T, H))        # CỬA X03.02A [-10.0, -8.5]
    links.append(create_box_link("wall_north_corr_3", -6.25, 0.75, Z, 4.5, T, H))      # [-8.5, -4.0]
    links.append(create_door_link("door_bcn_truong_khoa", -3.25, 0.75, Z, 1.5, T, H))  # CỬA X03.01B [-4.0, -2.5]
    links.append(create_box_link("wall_north_corr_4", -0.75, 0.75, Z, 3.5, T, H))      # [-2.5, +1.0]
    links.append(create_door_link("door_bcn_giao_vu", 1.60, 0.75, Z, 1.2, T, H))       # CỬA X03.01A [+1.0, +2.2]
    links.append(create_box_link("wall_north_corr_5", 2.85, 0.75, Z, 1.3, T, H))       # [+2.2, +3.5]

    # Tường ngoài cùng phía Bắc (tường bao toà nhà) tại Y = 5.5m
    links.append(create_box_link("wall_north_outer", -8.0, 5.5, Z, 23.0, T, H))
    # Các vách ngăn giữa 4 phòng BCN
    links.append(create_box_link("div_bcn_1", -14.0, 3.125, Z, T, 4.6, H))
    links.append(create_box_link("div_bcn_2", -8.0, 3.125, Z, T, 4.6, H))
    links.append(create_box_link("div_bcn_3", -2.0, 3.125, Z, T, 4.6, H))

    # =========================================================================
    # 2. HÀNH LANG BẮC: CẠNH NAM (Mép trên Khối Giữa X03.07) - Y = -0.75m
    # Toàn bộ vách tường liên tục và CỬA ĐÓNG KÍN vào X03.07
    # =========================================================================
    links.append(create_box_link("wall_mid_north_1", -13.5, -0.75, Z, 9.0, T, H))      # [-18.0, -9.0]
    links.append(create_door_link("door_mid_north_x0307", -8.25, -0.75, Z, 1.5, T, H)) # CỬA X03.07 [-9.0, -7.5]
    links.append(create_box_link("wall_mid_north_2", -2.75, -0.75, Z, 9.5, T, H))      # [-7.5, +2.0]

    # =========================================================================
    # 3. HÀNH LANG TÂY: CẠNH TÂY (Dãy 4 phòng PTN phía Tây) - X = -19.5m
    # Toàn bộ vách tường liên tục và 4 CỬA ĐÓNG KÍN ngăn robot vào phòng
    # =========================================================================
    links.append(create_box_link("wall_west_corr_1", -19.5, -0.875, Z, T, 3.25, H))    # [0.75, -2.5]
    links.append(create_door_link("door_west_co_dien_tu", -19.5, -3.25, Z, T, 1.5, H))  # CỬA X03.03 [-2.5, -4.0]
    links.append(create_box_link("wall_west_corr_2", -19.5, -6.25, Z, T, 4.5, H))     # [-4.0, -8.5]
    links.append(create_door_link("door_west_tu_dong_hoa", -19.5, -9.25, Z, T, 1.5, H)) # CỬA X03.04 [-8.5, -10.0]
    links.append(create_box_link("wall_west_corr_3", -19.5, -12.25, Z, T, 4.5, H))    # [-10.0, -14.5]
    links.append(create_door_link("door_west_khi_nen", -19.5, -15.25, Z, T, 1.5, H))   # CỬA X03.05 [-14.5, -16.0]
    links.append(create_box_link("wall_west_corr_4", -19.5, -18.25, Z, T, 4.5, H))    # [-16.0, -20.5]
    links.append(create_door_link("door_west_bm_cdt", -19.5, -21.25, Z, T, 1.5, H))    # CỬA X03.06 [-20.5, -22.0]
    links.append(create_box_link("wall_west_corr_5", -19.5, -23.625, Z, T, 3.25, H))  # [-22.0, -25.25]

    # Tường ngoài cùng phía Tây (tường bao) tại X = -25.0m
    links.append(create_box_link("wall_west_outer", -25.0, -10.25, Z, T, 31.5, H))
    # Vách ngăn các phòng phía Tây
    links.append(create_box_link("div_west_1", -22.25, -6.5, Z, 5.5, T, H))
    links.append(create_box_link("div_west_2", -22.25, -12.5, Z, 5.5, T, H))
    links.append(create_box_link("div_west_3", -22.25, -18.5, Z, 5.5, T, H))

    # =========================================================================
    # 4. HÀNH LANG TÂY: CẠNH ĐÔNG (Mép Tây Khối Giữa) - X = -18.0m
    # Toàn bộ vách tường liên tục và 3 CỬA ĐÓNG KÍN vào khối giữa
    # =========================================================================
    links.append(create_box_link("wall_mid_west_1", -18.0, -2.375, Z, T, 3.25, H))     # [-0.75, -4.0]
    links.append(create_door_link("door_mid_west_x0307", -18.0, -4.75, Z, T, 1.5, H))  # CỬA X03.07 [-4.0, -5.5]
    links.append(create_box_link("wall_mid_west_2", -18.0, -8.5, Z, T, 6.0, H))       # [-5.5, -11.5]
    links.append(create_door_link("door_mid_west_x0308", -18.0, -12.25, Z, T, 1.5, H)) # CỬA X03.08 [-11.5, -13.0]
    links.append(create_box_link("wall_mid_west_3", -18.0, -16.0, Z, T, 6.0, H))      # [-13.0, -19.0]
    links.append(create_door_link("door_mid_west_x0309", -18.0, -19.75, Z, T, 1.5, H)) # CỬA X03.09 [-19.0, -20.5]
    links.append(create_box_link("wall_mid_west_4", -18.0, -22.125, Z, T, 3.25, H))   # [-20.5, -23.75]

    # Vách ngăn bên trong khối giữa
    links.append(create_box_link("div_mid_1", -8.0, -8.4, Z, 20.0, T, H))
    links.append(create_box_link("div_mid_2", -8.0, -16.1, Z, 20.0, T, H))

    # =========================================================================
    # 5. HÀNH LANG ĐÔNG: CẠNH TÂY (Mép Đông Khối Giữa) - X = +2.0m (Tường liền)
    # =========================================================================
    links.append(create_box_link("wall_mid_east", 2.0, -12.25, Z, T, 23.0, H))

    # =========================================================================
    # 6. HÀNH LANG ĐÔNG: CẠNH ĐÔNG (Dãy 3 phòng PTN phía Đông) - X = +3.5m
    # Toàn bộ vách tường liên tục và 3 CỬA ĐÓNG KÍN ngăn robot vào phòng
    # =========================================================================
    links.append(create_box_link("wall_east_corr_1", 3.5, -1.375, Z, T, 4.25, H))     # [0.75, -3.5]
    links.append(create_door_link("door_east_do_luong", 3.5, -4.25, Z, T, 1.5, H))    # CỬA X03.10 [-3.5, -5.0]
    links.append(create_box_link("wall_east_corr_2", 3.5, -8.25, Z, T, 6.5, H))       # [-5.0, -11.5]
    links.append(create_door_link("door_east_cnc2", 3.5, -12.25, Z, T, 1.5, H))       # CỬA X03.11 [-11.5, -13.0]
    links.append(create_box_link("wall_east_corr_3", 3.5, -16.25, Z, T, 6.5, H))      # [-13.0, -19.5]
    links.append(create_door_link("door_east_in_3d", 3.5, -20.25, Z, T, 1.5, H))      # CỬA X03.12 [-19.5, -21.0]
    links.append(create_box_link("wall_east_corr_4", 3.5, -23.125, Z, T, 4.25, H))    # [-21.0, -25.25]

    # Tường ngoài cùng phía Đông tại X = 9.0m
    links.append(create_box_link("wall_east_outer", 9.0, -10.25, Z, T, 31.5, H))
    # Vách ngăn các phòng phía Đông
    links.append(create_box_link("div_east_1", 6.25, -8.5, Z, 5.5, T, H))
    links.append(create_box_link("div_east_2", 6.25, -16.5, Z, 5.5, T, H))

    # =========================================================================
    # 7. HÀNH LANG NAM (BAN CÔNG) - Y từ -23.75m đến -25.25m
    # =========================================================================
    # Mép Bắc hành lang Nam (mép dưới khối giữa) tại Y = -23.75m
    links.append(create_box_link("wall_mid_south", -8.0, -23.75, Z, 20.0, T, H))

    # Lan can Ban công Nam (màu xanh dương đặc trưng) tại Y = -25.25m
    links.append(create_box_link("balcony_railing", -8.0, -25.25, 0.55, 34.0, T, 1.1, r=0.2, g=0.45, b=0.85))

    # Tường hồi góc Tây-Nam & Đông-Nam
    links.append(create_box_link("wall_corner_sw", -22.25, -25.25, Z, 5.5, T, H))
    links.append(create_box_link("wall_corner_se", 6.25, -25.25, Z, 5.5, T, H))

    # Ghép tất cả các link thành file SDF hoàn chỉnh
    sdf_content = f"""<?xml version="1.0" ?>
<sdf version="1.8">
  <world name="iuh_x03_world">
    <physics name="1ms" type="ignored">
      <max_step_size>0.001</max_step_size>
      <real_time_factor>1.0</real_time_factor>
    </physics>

    <!-- Plugin vật lý và cảm biến bắt buộc cho Gazebo Harmonic -->
    <plugin filename="gz-sim-physics-system" name="gz::sim::systems::Physics" />
    <plugin filename="gz-sim-user-commands-system" name="gz::sim::systems::UserCommands" />
    <plugin filename="gz-sim-scene-broadcaster-system" name="gz::sim::systems::SceneBroadcaster" />
    <plugin filename="gz-sim-sensors-system" name="gz::sim::systems::Sensors">
      <render_engine>ogre2</render_engine>
    </plugin>

    <!-- Tắt hoàn toàn ô lưới để mặt sàn phẳng lì, sạch đẹp -->
    <scene>
      <grid>false</grid>
      <ambient>0.6 0.6 0.6 1.0</ambient>
      <background>0.88 0.88 0.88 1.0</background>
      <shadows>false</shadows>
    </scene>

    <!-- Ánh sáng mặt trời -->
    <light type="directional" name="sun">
      <cast_shadows>false</cast_shadows>
      <pose>0 0 35 0 0 0</pose>
      <diffuse>0.95 0.95 0.95 1</diffuse>
      <specular>0.3 0.3 0.3 1</specular>
      <direction>-0.3 0.2 -0.9</direction>
    </light>

    <!-- Mặt sàn toàn toà nhà: 60m x 60m phẳng lì sạch sẽ -->
    <model name="ground_plane">
      <static>true</static>
      <pose>0 0 0 0 0 0</pose>
      <link name="link">
        <collision name="collision">
          <geometry><plane><normal>0 0 1</normal><size>60 60</size></plane></geometry>
        </collision>
        <visual name="visual">
          <geometry><plane><normal>0 0 1</normal><size>60 60</size></plane></geometry>
          <material>
            <ambient>0.92 0.92 0.92 1</ambient>
            <diffuse>0.92 0.92 0.92 1</diffuse>
          </material>
        </visual>
      </link>
    </model>

    <!-- MÔ HÌNH TOÀ NHÀ TẦNG 3 NHÀ X - KHOA CÔNG NGHỆ CƠ KHÍ (IUH) -->
    <!-- Hành lang khép kín 100%, tất cả các phòng đều có CỬA ĐÓNG KÍN ngăn robot -->
    <model name="iuh_building_x03">
      <static>true</static>
      <pose>0 0 0 0 0 0</pose>
      {''.join(links)}
    </model>

  </world>
</sdf>
"""

    out_path = "/home/tinle/DATN/robot_service/ROS2/src/adam_bringup/worlds/iuh_x03_world.sdf"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(sdf_content)
    print(f"Đã tạo thành công toà nhà có cửa đóng kín 100%: {out_path}")

if __name__ == "__main__":
    main()
