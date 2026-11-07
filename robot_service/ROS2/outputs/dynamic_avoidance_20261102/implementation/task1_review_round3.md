## Verdict: **PASS** (Task1 scope). Không có Critical. 2 Important nhỏ, không chặn.

### Đã kiểm, đúng semantics
- `passingAxis`: tangent dương khi body dừng/nhiễu (<.15), khớp `data.path` hướng goal. Moving body dùng `corridorAxis` (−velocity, tức hướng robot đi). Hai nhánh cùng quy ước "front>0 = phía trước robot", đúng.
- Frozen axis: `predictive_critic.cpp:92-93` gán `cr/sr` từ commit trước `side_blocked`/`reuseCommit`. Vòng scoring `:150` dùng lại `preferred_cr/sr`. Không đảo axis do noise.
- `passingCorridor(...,committed=true)` `:152` bỏ nhánh tốc độ, nên không toggle quanh .15. Body phía sau vẫn bị loại (`front>=-person_radius`).
- Reset: rewind `:43`, goal change `:48` (goal pose, không dùng path), TTL `:77` + `prepare`, idle `:39`. Không có periodic replan reset.
- Revalidate trước reuse `:111`: thử lane cũ, rồi shallower cùng side, rồi side kia. Nếu tất cả blocked thì `valid=false`, không preference. Đúng yêu cầu I1.
- Safety giữ nguyên: penalty critical .10 không đổi, `:169` không override CostCritic, footprint .27/.26 không đổi.

### Important
**I-A** `test_predictive_gap.cpp:173-179` (`AxisFlipExpressesPhysicalSideInChosenFrame`, `none_flipped`): runtime luôn gọi `reuseCommit(...,1.,...)` ở `:111` nên nhánh `dot<0` là dead code. Test này vacuous với runtime. Bản sửa nhỏ nhất: bỏ tham số `dot`, xoá 2 test đó. Hoặc giữ nguyên nhưng thêm comment `// ponytail: dot unused at runtime (axis frozen)`. Không ảnh hưởng hành vi.

**I-B** `predictive_critic.cpp:38-39`: `tracks.empty()` với stamp còn mới cũng xoá toàn bộ `commits_`. Callback lọc `a[i+4]<.45||speed>1.5` `:28`, nên một spike tốc độ 1 frame làm mất commit. Body xuất hiện lại sẽ bị chọn axis/side lại từ đầu, có thể lật side giữa encounter. Sửa nhỏ nhất:
```cpp
if(age<-.1||age>ttl_){commits_.clear();last_score_time_=-1e9;}
if(tracks.empty()||age<-.1||age>ttl_){ RCLCPP_INFO_THROTTLE(...);return; }
```
TTL `:77` vẫn tự expire commit sau .6s, nên track loss thật vẫn reset. Đúng phạm vi "reset track expiration".

### Test coverage
27/37 test đều là helper-level. Hàm `score()` (freeze axis, cờ `preferred_committed`, reset `:39/:43/:48`) không có unit test runtime. Theo ruling I2 đã chấp nhận, bằng chứng Gazebo thay thế được (1 commit ổn định, 0 contact). Không yêu cầu tách helper thêm.

---

## Đề xuất CONFIG (không đổi code/stack, không nới safety)

Phân tích bằng chứng:
- Clearance .0588m < `critical_clearance` .10, nên robot vào vùng penalty 10000+ rất muộn, phải phanh gấp. Điều này giải thích tốc độ .11-.16 lúc encounter.
- `preferred_clearance=.25` làm soft penalty `predictivePenalty` gần như bằng 0 cho tới khi gap <.25m, nên không có gradient sớm. Comment trong code (`passingLane`, default `.70`) giả định .70.
- Horizon 1.6s × .6m/s ≈ .96m lookahead, cộng tốc độ người: closing ~1.0-1.2m/s. Người chỉ vào horizon khoảng 1.5s trước va chạm, quá muộn để lệch ngang mượt.

Đề xuất (tối thiểu, 2 thay đổi):

| Param | Hiện | Đề xuất | Lý do |
|---|---|---|---|
| `AdamPredictiveCritic.preferred_clearance` | .25 | **.50** | Gradient soft bắt đầu từ .50m, đẩy lệch sớm. Chỉ tăng cost nên an toàn hơn, không nới. |
| MPPI `time_steps × model_dt` | 1.6s | **~2.4s** (vd. `model_dt .05`, `time_steps 48`) | Lookahead ~1.45m theo robot, ~2.6m closing. Side preference (`passing_clearance .8`, `side_weight 35`) được kích hoạt sớm hơn ~0.8s. |

Giữ nguyên: `critical_clearance .10`, `passing_clearance .8`, `side_weight 35`, `cost_weight 20`, `vx_max .6`, footprint, CostCritic.

Lý do không chọn các thay đổi khác:
- Tăng `side_weight` sẽ cạnh tranh với wall cost, dễ ép robot sát tường.
- Tăng `cost_weight` sẽ tăng phanh, ngược mục tiêu giữ tốc độ steady.
- `.50` chứ không `.70` để tránh soft cost lan sang toàn hành lang hẹp, gây chậm cả lúc đi thẳng.

Rủi ro: horizon dài hơn tăng compute khoảng 50%. Cần kiểm controller frequency còn đạt.

Kiểm chứng cần chạy lại Gazebo (chưa phải acceptance):
1. Min clearance > .10.
2. Speed thẳng .5-.6.
3. Speed encounter ≥ .3.
4. Vẫn 1 commit duy nhất.
5. 0 contact.

Nếu speed encounter vẫn < .3, bước tiếp theo: `preferred_clearance .60`. Không động vào safety params.