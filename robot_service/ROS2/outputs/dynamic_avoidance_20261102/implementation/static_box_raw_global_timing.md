# Global costmap availability bound for guarded early body

**No captured global raw publication before false-body latch at 293.7 has a latest nonempty early-body candidate.** Both scan-header join and actual baseline body-message bag ordering yield empty latest clouds. Earlier nonempty clouds remain within `.6 s` TTL, but newer empty messages replace them.

Full candidate replay: 1,955 matched frames, 7 added early-cell samples. Guarded rule uses latched-first ordering, fresh center, ≥3 history points, and `.4+hypot(.27,.26)=.774833296 m` exclusion. No candidate actually published; only baseline publication times reused for bounded hypothetical availability.

| Global raw header | Latest candidate by scan header | Latest body by bag receipt order | Most recent earlier early cloud | Availability |
|---|---|---|---|---|
| 290.843 | 290.8, empty | 290.8, empty | none | none |
| 291.856 | 291.8, empty | 291.8, empty | 291.7, age .156 s | overwritten by empty |
| 293.020 | 293.0, empty | 292.9, empty | 292.8, age .220 s | overwritten by empty |
| 294.089 | 294.0, one latched body | 294.0, one latched body | 292.8, age 1.289 s | baseline latched body only |

First eligible latching-track candidate was 292.3; latest was 292.8. No captured global raw publication falls inside those nonempty windows. First following captured publication is 293.020, after empty scan messages at292.9/293.0. At291.856 isolated earlier candidate291.7 is already replaced by empty291.8. Body-layer subscription stores `bodies_=*msg`, including empties; `updateBounds` requires latest message nonempty and `-.1<=age<ttl_`. It does not search backward for a still-fresh nonempty cloud.

Configured global `update_frequency=1.0` and `publish_frequency=1.0` support examining this phase. All examined `Costmap.metadata.update_time` values are **0**; usable times are raw message header and nearby recorded `/clock` (291.861,293.023,etc.). Headers are publication evidence, **not exact callback/updateBounds acknowledgments**. Recorder body order likewise does not prove subscriber execution order. An unseen internal update, recording loss, or scheduling change could alter actual consumption; this report does not claim impossibility of early coverage.

Bounded decision: captured baseline timing gives **zero demonstrated global opportunities before293.7** for guarded candidate. Early eligibility alone therefore gives no evidence that proposed publication-only live trial would change global planning. Reject “early samples guarantee global coverage” rationale; a trial would need to resolve timing/consumption uncertainty explicitly before interpreting planner behavior.

Evidence: `static_box_raw_global_timing.json` contains raw header, record timestamp, recorded clock, metadata update_time, and both candidate joins. Assertions checked both pre-latch global rows and confirmed zero eligible latest early clouds. No product or simulator changes.
