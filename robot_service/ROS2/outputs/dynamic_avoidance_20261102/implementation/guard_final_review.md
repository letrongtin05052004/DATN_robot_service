**PASS**. No blocking issues in scoped diff.

**`rectangular_corner`**
- `range(2,len(part)-2)` is safe. `len<7` early return leaves at least 3 candidate vertices.
- `lu*lv` division is safe. Guard ensures `lo>=.035`, so no zero divide.
- Accept rule `lo>=.07 or (lo>=.035 and hi>=.14)` matches the stated intent. Since `hi>=.14 > 2r=.134`, at least one face is longer than a leg diameter, so a leg arc cannot satisfy it on length alone. `cos .3` and residual `.012` gates are unchanged.
- Runs after the 40-point downsample, so cost is bounded at O(36·40).
- Box seeds 0/7/8 depend on `randint(3,18)` yielding ≥7 points total. You report them passing, so the test is deterministic and fine.
- Circle sweep (7 radii × 4 arcs × 20 seeds, σ=.003) covers the rejection side.

**`risk_limit` caps**
- Only `close_steer` `.30→.35` and `approach_steer` `.40→.45` changed. Both `imminent_*` branches and conditions are unchanged.
- Test expectations match the branch geometry:
  - `(1.2,.7)`: d=1.39 → `.35`
  - `(1.2,.3)`, transverse 0: d=1.24 → `.35`
  - `(1.8,1.4)`: d=2.28 → `.45`
  - `(2,0)`: d=2.0 → `.45`
- The `AdvisoryLimiter` test feeds `.3` directly and does not depend on the cap change.
- No `cmd_vel` publisher. The `was_moving` retention, body, and track bodies are untouched.

**Non-blocking**
- `risk_limit` docstring "Caps are 0.3..0.5" is stale. Should read 0.35..0.5.
- No boundary test for the asymmetric rule. A box corner with faces .035/.13, which should be rejected by the guard, would pin the "do not widen" ceiling. Add one if this rule is touched again.

Not claimed: sim clearance, near-min improvement (.197), or speed audit pass. These are pending a runtime rerun of the oncoming scenario.