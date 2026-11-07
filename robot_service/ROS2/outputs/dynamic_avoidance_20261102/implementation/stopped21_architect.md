## Primary suspect: committed side flips silently mid-encounter

Numbers at `182.7` do not fit side=+1.

- Body line is y=-0.52 (odom). Lane +1 target is y=+0.23. Robot was at y≈0.19-0.20, already on the lane.
- Best end is (3.70,-0.16). With side=+1 its lateral offset is +0.36, deficit (0.75-0.36)/.25 = 1.56, so `def` would be about 35·2.4 ≈ 85.
- Log shows `def=935`. That means deficit ≈5.2, or about 1.29 m short of the lane. Only side=-1 (the opposite lane, past the body line) gives that magnitude: (0.75+0.36..0.42)/.25 ≈ 4.4-4.7.
- `cwz0=-0.683` and `head=144.83` fit a hard steer toward the other lane.

The mechanism is in `side_blocked`:

```cpp
const double shift=(px-rx)*cr+(py-ry)*sr-1.;
double x=px-shift*cr+along*cr ...
```

The probe sits **1 m ahead of the robot**, not at the body. As front distance shrinks below about 1 m, the probe moves past the body. Probe cells at lateral 0.47-1.03 m can then hit 254 (wall or person footprint), or fail `worldToMap` at the rolling costmap edge. Both count as blocked.

`reuseCommit` then tries `kept` at 0.75 (blocked), then 0.70 (blocked), then `-kept` at 0.75. It returns side=-1 with distance 0.75. That explains why the log still says `lane=0.75`.

The reuse branch does not log, so the flip is invisible. Lane +1 becomes lane -1, and MPPI dives through the body line. That is the "turned north into person" you saw.

Later recommits (`selected=1` every ~6-7 s) are new commits. `p[4]` (confirmation born) shifts, `commitMatches` fails on `born`, and a fresh commit picks side +1 again. The two lanes oscillate against each other.

## Secondary: deadlock at (3.90,0.01), yaw 0.59

- `gap≈14` means penalty ≈0.56, so the predicted gap is ≈0.18 m.
- Lateral clearance is 0.53 m, but the footprint half-width plus person radius is 0.26+0.30 = 0.56 m. Straight-forward motion is infeasible, so the only escape is lateral (+y) first.
- `cruise` (150-187) wants 0.40 m/s, while every forward sample raises gap or native cost. All samples are roughly equal, and the averaged control comes out near zero.
- RotationShim: yaw error 0.59 exceeds the 0.50 threshold. Each `FollowPath` restart after progress failure re-arms `rotate_to_heading_once`. The shim tries to rotate back toward the path heading. If that rotation fails its collision check (the person is in the costmap), the shim outputs 0,0.
- Verify whether `navv0w0` comes from the shim or from MPPI. MPPI logs still print, but that alone does not prove which one is commanding.

## Native path vs frozen lane

This is plausible but not yet proven. The `native` spikes (546, 333, 430 at 195-220 s) look like path updates where PathAlign or PathFollow pull toward a re-planned route. If the global planner routes on the -y (map north) side of the person, it fights the frozen +1 lane.

## Inspection order, no code yet

1. **Side flip proof:** add a log in the `matched` branch printing `matched->side`, `keep.side`, `keep.valid`, and the probe cell (x, y, cost) that blocked. Expect a flip around t≈182.
2. **Probe location:** at t 179-183, compute probe x = rx+1 against body x 4.35. Confirm the probe passes the body and lands on a 254 cell or outside the map.
3. **Saved `/plan` and `/local_plan`:** compare the path y near x≈4.35 against the body (y=-0.52). If the plan passes the -y side, native and the frozen lane conflict.
4. **RotationShim:** check controller_server for shim rotate or collision messages at 145-155. Compare angle error against 0.50 after each `FollowPath` restart.
5. **Commit identity:** log `p[4]` per frame. Confirm born-time drift breaks `commitMatches` and causes repeated fresh commits.
6. **False vy jump (`gap=208500` at 281.7):** a separate tracker glitch. It is not the root cause; ignore it for now.

Likely fix direction once the flip is confirmed: anchor the probe at the body (`shift` relative to `px`, not robot+1), and forbid side flips once committed, falling back to no preference instead. This uses existing logic only; no new planner or mode.