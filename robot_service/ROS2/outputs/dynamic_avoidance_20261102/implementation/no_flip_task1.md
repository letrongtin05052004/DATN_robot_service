# Task 1 — reuseCommit containment (minimal A): commit side never flips mid-encounter

## Root cause
`reuseCommit` treated a blocked committed lane as "prepare an alternative" and
fell through to `passingLane(kept, preferred, blocked)`, which scans the
opposite side and can also re-open lanes DEEPER than the committed distance
whenever `preferred > committed_distance`.

Debug evidence (launch_lane_debug.log.1793616095.113): side 1, lane .75,
probe (4.40,-0.15) cost 254, body (4.29,-0.62), robot (3.10,0.21) → immediate
`old=1 new=-1`; later the mirror flip `old=-1 new=1`. Raw body jitter vs .4m
LETHAL causes an observed-body reconstruction that briefly blocks the footprint
probe even while the current passing lane is physically viable. Each transient
probe failure therefore changed the physical passing side, and the commit
oscillated side ↔ side every cycle, producing a repeated deadlock.

## Fix (single production edit, header only)
`src/adam_corridor_controller/include/adam_corridor_controller/predictive_gap.hpp`

```cpp
template<class Blocked>
inline Reuse reuseCommit(double committed_side,double committed_distance,double dot,double /*preferred*/,Blocked blocked){
 const double kept=dot>0.?committed_side:-committed_side;
 for(double distance=committed_distance;distance>=.70-1e-6;distance-=.05){
  if(!blocked(kept,distance))return {kept,distance,true};
 }
 return {kept,committed_distance,false};
 // ponytail: no opposite-side recovery mid-commit; add only with persistent
 // blocked runtime evidence.
}
```

Behavior:
- Physical side still expressed in the current chosen frame (`kept`), unchanged.
- Only the committed physical side is revalidated; distance walks shallower in
  .05m steps down to the existing .70m floor. Shallower same-side lanes allowed.
- Never deeper than `committed_distance`, never the opposite side.
- All blocked → `{kept, committed_distance, false}`: invalid preference only.
  Commit state is NOT cleared here (the critic already keeps it), so the next
  cycle revalidates the same physical side. Physical native gap cost and
  cruise-off remain in effect for that cycle.
- `preferred` retained unnamed (`/*preferred*/`) for call-site compatibility;
  it no longer influences reuse.
- Acquisition path (`passingLane` in the uncommitted branch) untouched: the
  initial lane may still choose either side.
- No radius/footprint/mask-cost shrink. No guidance, cruise, config, or critic
  logging change.

## TDD
RED (before production edit), 3 intended failures, no compile errors:
- `PassingCommit.CommittedLaneFreeReusesThenBlockedStaysInvalid` — obsolete
  "blocked committed side picks the free alternative" expectation replaced by
  `valid=false`, `side=kept`, `distance=committed`. Failed: `alt.valid` true,
  `alt.side` -1.
- `PassingCommit.AxisFlipExpressesPhysicalSideInChosenFrame` — obsolete flip
  expectation in the flipped frame replaced by invalid + same physical side.
  Failed: `alt.valid` true, `alt.side` 1 instead of -1.
- `PassingCommit.OppositeFreeAfterCommitStaysInvalidInEveryFrame` (new
  regression) — only committed physical side blocked, opposite free, both
  `dot>0` and `dot<0`, both committed signs. Failed in all 4 combinations.

New/updated passing tests (all GREEN after header fix):
- `OppositeFreeAfterCommitStaysInvalidInEveryFrame` — no opposite recovery.
- `SameBlockedOneCycleThenFreeKeepsPhysicalSide` — transient block yields
  invalid; next free cycle returns the SAME physical side, same distance.
- `ShallowerSameSideAllowedButNeverDeepens` — same-side .85 accepted from .90;
  `preferred` .95/1.05/1.20 from committed .70/.75/.80 never deepens, floor
  respected.
- `InitialAcquisitionMayStillChooseEitherSide` — acquiring may still take the
  free opposite side and shallower same-side lanes.

## Result
`run_check cpp`: `Summary: 68 tests, 0 errors, 0 failures, 0 skipped`
(was 64; +4 new tests, 2 obsolete flip expectations rewritten). All prior tests
except those explicit flip expectations preserved. Sim not started/stopped;
debug logging untouched.
