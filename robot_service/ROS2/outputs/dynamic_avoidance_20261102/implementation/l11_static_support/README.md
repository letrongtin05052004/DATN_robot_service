# L1.1: bằng chứng free-space + hạ cấp track (Claude, 2026-11-03)

Gốc phải là L1 hiện tại: sha256 scripts/dynamic_speed_guard.py = 7f186d1b…f5a2.
Chỉ đổi 1 file: scripts/dynamic_speed_guard.py (class StaticSupport + 1 dòng gọi update). L2, critic, YAML giữ nguyên.

## Root cause (tổng duyệt, replay tái hiện đúng 845.3 / 893.3)
- LiDAR sim có FOV 200° (angle ±1.7453, 360 tia, inc 0.009723), có vùng mù phía sau 160°.
- N1: lộ ra sau góc tường. E1: rơi vào vùng mù sau lưng, xuất hiện lại khi robot xoay tại arrival.
- Cả hai: các ô chưa đủ 1 s lịch sử → f = 0 được coi là "sạch" → promote ở tuổi 0.5 s → hysteresis khóa.

## Thiết kế
(b) Điều kiện promote mới: fresh ≥ 0.5. fresh = tỷ lệ điểm hỗ trợ (bán kính 0.30) nằm ở ô mà một tia cũ
    (scan cách đây 0.2–1.0 s) đã ĐI XUYÊN QUA (range > d + 0.10). Ô ngoài FOV = chưa quan sát, KHÔNG phải
    trống. Thiếu điểm (< 3) = chưa biết → chặn.
(a) Backstop: track đã was_moving, độ dịch suốt đời (median 3 mẫu) < 0.20 m, và f ≥ 0.9 liên tục ≥ 1 s
    → hạ cấp. Sau đó cần thêm cửa sổ CLEAN và fresh mới promote lại được.
Production truyền tia thật: update(t, points, origin, (a+angle_min, angle_increment, ranges)).
Replay ước lượng tia từ points (fit inc, 0 mismatch trên fixture).

## Biên (giá trị fresh tại thời điểm baseline sẽ promote)
Track giả: rehearsal 0.00 / 0.06; run1 0.01; fix_A 0.03; fix_B 0.05. Người thật: 1.0 ở cả 3 fixture.
Quét FRESH_MIN .3–.7, MARGIN .05–.20, WINDOW .6–1.5, LAG .1–.3: kết quả không đổi.

## Lệnh cho Antigravity (chạy từ ROS2/), D=outputs/dynamic_avoidance_20261102/implementation, L=$D/l11_static_support
cp scripts/dynamic_speed_guard.py $L/before_l11_dynamic_speed_guard.py
patch -p1 < $L/l11_dynamic_speed_guard.diff
python3 -I $L/test_l11_static_support.py scripts/dynamic_speed_guard.py                    # L11_UNIT_PASS
python3 -I $L/check_l11_replay.py $D/l1l2_static_support/before_dynamic_speed_guard.py scripts/dynamic_speed_guard.py \
  $D/l1l2_static_support/fixtures $D $L/fixtures/rehearsal_leg2.json.gz                     # L11_REPLAY_PASS
python3 -I tests/check_dynamic_scenarios.py                                                 # 146 OK
Mutation bắt buộc RED (thay dòng rồi chạy lại unit hoặc gate):
  M1 blocks() bỏ "or not track.get('fresh_ok',False)"   → unit AssertionError + L11_REPLAY_FAIL
  M2 thay "if not 0<=i<len(ranges):continue" bằng "i%=len(ranges)" → unit AssertionError
  M3 bỏ "track['was_moving']=False;" trong nhánh demote → unit AssertionError
Lưu ý: l1l2_static_support/test_l1_static_support.py fail ở test 6 là CÓ CHỦ ĐÍCH (L1.1 chặn tiếp khi không có
free-space). Bộ test mới thay thế bộ cũ.

## Rủi ro
- Người đứng yên từ trước, hoặc đi ra từ vùng mù / sau góc khuất: không có ô trống trước đó → body trễ cho tới
  khi họ đi vào vùng đã quan sát (vài frame). Va chạm vẫn do obstacle layer + collision_monitor đảm nhiệm.
- Người ở xa thưa điểm (< 3 điểm trong 0.30 m) bị chặn cho tới khi đủ điểm.
- Chưa replay được kịch bản người đi ra từ sau góc khuất (chưa có fixture).
