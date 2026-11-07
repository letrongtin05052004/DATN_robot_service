**1. corridorAxis nhiễu**
Test fail: `corridorAxis(0.01, 0, map_yaw)` → kỳ vọng giữ trục cũ / `nullopt`; hiện trả trục ngẫu nhiên.
Fix: `if (vx*vx + vy*vy < kMinSpeed2) return last_axis_;` với `kMinSpeed2 = 0.05*0.05`. Không suy trục từ vector dưới ngưỡng.

**2. was_moving dính người đã đứng**
Test fail: người đứng 2s → kỳ vọng `was_moving == false`; hiện `true`.
Fix: `was_moving_ = (speed2 > kMinSpeed2);` hoặc decay theo thời gian, không giữ cờ vĩnh viễn.

**3. oncomingCorridor loại stationary khỏi passing-side penalty**
Test fail: người đứng lệch phải lane, `along ≈ 0` → kỳ vọng `side_blocked == true`; hiện `false` vì `along < -0.12`.
Fix: tách `side_blocked` = dấu lateral + khoảng cách ngang, bỏ điều kiện `along` cho stationary. Giữ `oncoming` với `along < -0.12`.

**4. commit reuse không gọi side_blocked**
Test fail: lane bị chặn + commit cũ → kỳ vọng re-plan; hiện reuse.
Fix: trước reuse `if (side_blocked(lane)) { invalidate_commit(); replan(); }`.

**5. Forecast layer stale khóa master costmap**
Test fail: publisher ngừng, `current_ = false` quá timeout → kỳ vọng master chạy tiếp; hiện treo.
Fix: master `wait current` có timeout; quá hạn coi stale = current (hoặc drop layer). Không coi soft cloud là tường hard.

**6. Homing SUCCEEDED sau remove**
Chưa tái hiện → không khẳng định nguyên nhân.
Test fail: remove goal → không được report `SUCCEEDED`.
Fix tối thiểu: guard transition, chỉ `SUCCEEDED` khi goal còn trong action server. Giữ behavior nếu không tái hiện; cần integration xác nhận.

**7. MPPI quay/tiến nhỏ khi guard `limit=0`, `risk=[]`**
Không do speed clamp. Nghi thiếu valid trajectory / critic phạt sai, không phải corridor. Test: scene trống, `risk=[]`, có path hợp lệ → MPPI không chọn vận tốc dưới ngưỡng. Không clamp minimum khi unsafe.

**Cần integration:** (5) forecast timeout, (6) homing, (7) MPPI — cần bag/TF thật. (1)–(4) unit test đủ.