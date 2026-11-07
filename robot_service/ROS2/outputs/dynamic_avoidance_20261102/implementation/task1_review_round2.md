**Verdict: CHANGES_REQUIRED**

Không thấy lỗi Critical về safety. CostCritic collision và velocity không bị override, penalty critic vẫn hữu hạn, không đụng speed limit. Có 2 Important và vài cleanup.

## Important

**I1. `predictive_gap.hpp:70`: revalidate lane băng qua người trước khi thử lane hẹp cùng phía.**

Khi lane committed bị chặn ở `committed_distance`, `passingLane(-kept,…)` quét phía đối diện trước, rồi mới quay lại `kept` ở .70–.80. Phía đối diện có thể đúng là lane người đang đi tới. Như vậy trái với `passingLane`, vốn ưu tiên "shallower lanes on the same side before crossing", và trái với yêu cầu đã duyệt "giữ committed axis/side trong encounter".

Fix nhỏ nhất:
```cpp
auto alt=passingLane(kept,preferred,blocked);
```
Test `alt`, `shallow`, `none` vẫn pass. Nên thêm 1 case: kept bị chặn ở .80, free ở .75, đối diện free thì phải ra `side==kept`, `distance≈.75`:
```cpp
auto same=reuseCommit(1.,.8,1.,.8,[](double s,double d){return s>0.&&d>.76;});
EXPECT_DOUBLE_EQ(same.side,1.);EXPECT_NEAR(same.distance,.75,1e-8);
```

**I2. Tests không chứng minh runtime. Logic quyết định nằm trong `predictive_critic.cpp:78-132` và không test nào chạm tới.**

Các chỗ vacuous hoặc lệch runtime:
- `reuseCommit(...,dot,...)`: runtime luôn truyền `1.` (`predictive_critic.cpp:111`). Vì vậy `AxisFlipExpressesPhysicalSideInChosenFrame` và `none_flipped` test một nhánh không bao giờ chạy.
- `PassingState::prepare` có goal/rewind/TTL/`lost` riêng. Nhưng runtime đã clear `commits_` ở `:43`, `:48`, `:77` trước đó, và luôn gọi `lost=false`. Test `PassingState,...` vì vậy chứng minh một code path trùng lặp, không phải path quyết định.
- Các phần sau chưa test: freeze axis (`:93`), dùng `cr/sr` đã freeze trong scoring (`:150`), gate `preferred_valid` khi mọi lane bị chặn (`:151`), idle clear (`:39`), và việc một track đang dừng giữ subject khi `|v|` vượt ngưỡng .15.

Fix nhỏ nhất: đưa thân vòng lặp `:79-131` vào header thành 1 hàm free, rồi gọi nó từ critic:
```cpp
struct LaneDecision{double side,distance,cr,sr;bool valid,committed;};
template<class Blocked>
LaneDecision decide(std::vector<PassingState>&commits,const std::array<double,5>&p,double px,double py,
  double rx,double ry,double yaw0,std::array<double,2> free_axis,double now,double ttl,
  double gx,double gy,double gyaw,double side_distance,double radius,Blocked blocked);
```
Thêm 1 test runtime chạy chuỗi nhiều cycle:
1. Commit một track đi ngược chiều với `v=(-.3,0)`.
2. Cycle sau, cùng `born`, đặt `v=(.02,.10)`. Axis đổi nếu tính lại, nhưng phải giữ `cr/sr/side` cũ.
3. Chặn kept lane. Kỳ vọng ra lane hẹp cùng phía (theo I1).
4. Chặn tất cả lane. Kỳ vọng `valid=false`.
5. Đổi goal >5cm. Kỳ vọng commit bị clear.
6. Same goal, path đổi. Kỳ vọng commit giữ nguyên.

## Minor (deletion)

- Xóa param `dot` khỏi `reuseCommit` (`hpp:65,68`) và 2 test flip. Axis đã freeze nên frame không thể lật. Xóa luôn `erase()` (`hpp:98`) và param `lost` (`hpp:88`) vì không ai dùng.
- Chọn một chỗ giữ epoch reset. Hoặc giữ `prepare()` và xóa `goal_*_`/`last_score_time_` ở `critic.cpp:43-49,176`, hoặc ngược lại. Hiện có 2 nguồn sự thật, sau này dễ lệch nhau.
- `critic.cpp:112-115`: khi `!keep.valid`, commit vẫn sống với side cũ nhờ `touch`. Cycle sau sẽ revalidate lại side cũ. Hành vi này chấp nhận được (không có preference là an toàn), nhưng nên ghi comment `ponytail:` để người sau không "sửa" thành switch side.
- `critic.cpp:82-86`: hai track có thể match cùng một commit nếu ở gần nhau (<.8m, cùng `born` ±.01). Rủi ro thấp. Khi cần chắc chắn thì đánh dấu commit đã được claim trong cycle.

## Đã kiểm, OK

- `passingAxis` fallback dùng tangent dương của `data.path`, đúng hướng robot tới goal. Moving track dùng `-v`, tức là hướng đi của ego. Heading penalty không ép robot quay ngược.
- Gate cho track dừng không phụ thuộc yaw, body phía sau bị loại (`front>=-radius`). Body cùng chiều phía sau bị loại bởi `along<-.12` và `heading>.05`.
- Reset khi goal đổi pose >5cm hoặc yaw >.4rad, khi clock rewind, khi track idle/TTL. Không có periodic replan reset vì đi theo `data.goal`, không theo path.
- Mức sàn lane .70 lớn hơn .27+.30+.10. Sample footprint ±.28 dùng cost 254 (lethal) nên không nới physical body.
- `side_blocked` có chặn ngoài map (`worldToMap` fail coi là blocked).

Skipped: review các task khác và launch/params. Cần làm khi merge Task2.