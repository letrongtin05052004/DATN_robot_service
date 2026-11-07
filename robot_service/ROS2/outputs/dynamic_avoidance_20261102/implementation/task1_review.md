**Kết luận: CHANGES_REQUIRED**

## Critical

**1. `predictive_critic.cpp:103`: revalidate sai side khi axis đảo dấu.**
`matched->side` lưu theo axis cũ (`matched->cr/sr`). Nếu `dot<0`, side vật lý trong axis hiện tại là `-matched->side`. Đây là case thật: người oncoming dừng lại hoặc đi tiếp khiến axis chuyển giữa `corridorAxis` (≈ `+tangent`) và `-tangent`, nên `dot≈-1`. Code đang kiểm lane phía đối diện lane đã commit. Kết quả: reuse lane bị chặn tường, hoặc bỏ lane còn trống rồi đổi bên, vi phạm yêu cầu "giữ committed axis".
Bản sửa:
```cpp
const double dot=matched->cr*cr+matched->sr*sr;
const double kept=dot>0.?matched->side:-matched->side;
if(!side_blocked(kept,matched->distance)){
 side=kept;selected_distance=matched->distance;
 *matched={p[4],px,py,p[2],p[3],side,now,cr,sr,selected_distance};
} else {
 auto alt=adam_corridor_controller::passingLane(-kept,side_distance_,side_blocked);
```
Dòng 109 cũng phải dùng `-kept`, không dùng `-matched->side`.

## Important

**2. Test chưa chứng minh runtime, helper vacuous.**
- `test_predictive_gap.cpp:80-87` có tên "LaneRevalidationKeepsPreference" nhưng chỉ gọi lại `passingLane`, logic đã có test ở dòng 40-47. Test này không chạm tới nhánh commit reuse/revalidate (`predictive_critic.cpp:102-116`), đúng chỗ bug #1. Vì vậy 27 test pass không chứng minh semantics.
- `goalChanged`/`timeRewound` chỉ là phép so sánh một dòng. Test không chứng minh `commits_.clear()` thực sự chạy trong `score()`.

Fix nhỏ nhất: tách quyết định reuse ra pure function trong header rồi test trực tiếp, không cần dựng Nav2.
```cpp
// predictive_gap.hpp
struct Reuse {double side,distance;bool valid;};
template<class Blocked>
inline Reuse reuseCommit(double committed_side,double committed_distance,double dot,double preferred,Blocked blocked){
 const double kept=dot>0.?committed_side:-committed_side;
 if(!blocked(kept,committed_distance))return {kept,committed_distance,true};
 auto alt=passingLane(-kept,preferred,blocked);
 return {alt.side,alt.distance,alt.available};
}
```
```cpp
TEST(PassingCommit,AxisFlipKeepsPhysicalSideAndRevalidatesIt){
 // committed +1 on old axis; axis flipped => physical side is -1 now
 auto r=reuseCommit(1.,.8,-1.,.8,[](double s,double){return s>0;});
 EXPECT_TRUE(r.valid);EXPECT_DOUBLE_EQ(r.side,-1.);EXPECT_DOUBLE_EQ(r.distance,.8);
 auto b=reuseCommit(1.,.8,-1.,.8,[](double s,double){return s<0;});
 EXPECT_TRUE(b.valid);EXPECT_DOUBLE_EQ(b.side,1.);
 auto none=reuseCommit(1.,.8,1.,.8,[](double,double){return true;});
 EXPECT_FALSE(none.valid);
}
```
Sau đó `predictive_critic.cpp:102-116` gọi `reuseCommit`, xóa phần duplicate.

**3. `predictive_critic.cpp:102`: `matched` nhưng `|dot|<=.7` thì rơi xuống nhánh 117 và ghi đè commit bằng lane mới.**
Đây là đổi axis giữa chừng encounter (ví dụ path tangent lệch khi robot vào khúc cua). Bên commit bị thay mà không revalidate, trái yêu cầu giữ committed axis. Fix: trong encounter, dùng axis đã commit nếu `matched` (`cr=matched->cr;sr=matched->sr;`) trước khi tính `side_blocked`. Cần làm hoặc ghi rõ `ponytail:` là chấp nhận.

## Đã kiểm, OK
- `data.path` tangent `x(b)-x(0)`, `b<=5`: đúng hướng từ robot tới goal. `data.goal` dùng làm goal pose: đúng.
- Reset commit khi idle/TTL, clock rewind (`<prev-.2`), goal dịch `>=.75m`: đúng. Không có periodic replan reset.
- Stopped gate (`passingCorridor`) không phụ thuộc ego yaw, loại body phía sau, giới hạn 4.5m/1.1m: đúng ý.
- Noise `<.15 m/s` fallback về path tangent: không đảo axis do noise.
- `passingLane` ngưỡng `.70 = .27+.30+.10+margin`: không nới safety. `predictivePenalty` critical vẫn ở mức 1e4. Không override CostCritic/collision. Không chạm velocity, nên speed constraint không bị ảnh hưởng.
- `:145` dùng `cr==0.&&sr==0.||!valid`: precedence đúng nhưng sẽ có `-Wparentheses`. Nên thêm ngoặc.

## Minor
- `:95` set `valid` theo `lane.available` thay vì kết quả reuse. Sau fix #1 nên lấy `valid=r.valid`.

Bỏ qua: integration test cho `score()` với mock `CriticData`. Thêm khi có fixture Nav2 MPPI trong repo.