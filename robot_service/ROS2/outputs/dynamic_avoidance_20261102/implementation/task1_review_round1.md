**Verdict: CHANGES_REQUIRED**

Safety không bị nới. `predictedGap` + `predictivePenalty` vẫn tính trên mọi track, không phụ thuộc commit. Không override CostCritic. Lỗi chính: tests chỉ chứng minh helper, chưa chứng minh vòng lặp runtime.

## Important

**1. Tests không phủ logic chọn lane runtime (`predictive_critic.cpp:78-130`)**

27 tests chỉ gọi helper. Logic thật chưa được test:
- match, rồi `prepare`, rồi `touch`, rồi freeze `cr/sr`
- `reuseCommit(...,1.,...)` hoặc nhánh `passingLane`
- push vào `commits_`

Hậu quả:
- `AxisFlipExpressesPhysicalSideInChosenFrame` vacuous ở runtime, vì runtime luôn truyền `dot=1.` (`:110`). Nhánh `dot<0` là dead code.
- `PassingState.prepare` goal/rewind cũng gần dead. Critic đã `commits_.clear()` ở `:43` và `:48` trước khi tới `:87`, nên `prepare` chỉ còn tác dụng refresh `last`.
- Chưa test nào chứng minh "stopping person giữ axis đóng băng qua nhiều cycle".

Sửa nhỏ nhất: đưa thân loop `:79-129` vào header thành hàm thuần, template theo `Blocked`. Critic gọi hàm này, test gọi cùng hàm.

```cpp
struct LaneChoice{double side,distance,cr,sr;bool valid;};
template<class Blocked,class AxisFn>
inline LaneChoice chooseLane(std::vector<PassingState>&commits,const std::array<double,5>&p,
  double px,double py,double rx,double ry,double now,double gx,double gy,double gyaw,
  double ttl,double preferred,AxisFn axis,Blocked blocked);
```

Thêm 1 test nhiều cycle:
1. Cycle 1: v=(-.3,0), commit side +1.
2. Cycle 2: v=(0,.1), lúc này `passingAxis` trả tangent (0,1). Expect `cr,sr` vẫn (−1→ axis cũ) và `side==+1`.
3. Block `side>0`: expect side -1.
4. Block cả hai: expect `valid==false`.
5. Đổi goal, clear ở cấp critic: expect commit mới.

Xoá `dot` khỏi `reuseCommit` và xoá test AxisFlip, vì axis đã đóng băng. Xoá luôn rewind/goal trong `prepare`, vì critic đã sở hữu các reset này. Như vậy chỉ còn 1 nguồn sự thật.

**2. Gate nhảy quanh 0.15 m/s (`predictive_gap.hpp:50`)**

Người giảm tốc qua ngưỡng .15 m/s làm gate chuyển giữa `oncomingCorridor` và `passingCorridor`. Axis đã đóng băng, nhưng side cost bật/tắt theo noise tốc độ. Hậu quả là MPPI giật giữa encounter. Điều này vi phạm "giữ committed trong encounter".

Sửa nhỏ nhất: khi đã matched, dùng gate stopped (chỉ front/offset theo axis đóng băng), bỏ qua tốc độ.

```cpp
// cpp:150
const bool subject=preferred_committed[pi]
  ? adam_corridor_controller::passingCorridor(rx,ry,px,py,0.,0.,cr,sr,yaw0,radius_)
  : adam_corridor_controller::passingCorridor(rx,ry,px,py,p[2],p[3],cr,sr,yaw0,radius_);
```

Push `preferred_committed.push_back(matched!=nullptr)` ở `:129`.

Lưu ý: với axis của người oncoming, `front` dương nghĩa là người ở phía trước theo hướng robot đi. `corridorAxis` trả về -v, tức hướng robot. Vậy gate stopped vẫn đúng.

**3. Hết slot thì side tự do lật (`cpp:119`)**

Khi `commits_.size()>=24`, preference vẫn `valid=true` nhưng không được lưu. Mỗi cycle side được tính lại từ offset, nên khi offset≈0 thì side lật theo noise.

Sửa: `valid=commits_.size()<24;` đặt trước push. Không commit được thì không áp preference, chỉ còn gap cost.

## Minor (không chặn)

- `commitMatches` born tolerance .75s (`hpp:101`, trước đây .01). Hai người confirm cách nhau <.75s và cách <.8m có thể bị swap. Nếu `confirmation_age` ổn định, giảm xuống .2.
- `tracks.empty()` một frame là clear toàn bộ (`cpp:39`). Hợp với yêu cầu "reset track expiration". Nếu detector hay drop frame thì đổi sang điều kiện chỉ theo `age>ttl_`.
- `path_tx` dùng `data.path` index 0→5, đúng hướng gần robot tới goal. Nếu path ngắn (<2 điểm), stopped body bị bỏ qua passing và chỉ còn gap cost. Chấp nhận được.

## Đạt

- Freeze axis trước khi gọi `side_blocked`.
- Revalidate lane trước khi reuse.
- Cả hai bị block thì không có preference.
- Footprint check vẫn ≥ `.70` (`.27+.30+.10`).
- Heading axis dùng +tangent, không đảo theo hướng người.
- Không reset khi replan path cùng goal.
- Speed limits không bị đụng.

Bỏ qua: integration test với costmap/MPPI thật. Thêm khi có rosbag encounter.