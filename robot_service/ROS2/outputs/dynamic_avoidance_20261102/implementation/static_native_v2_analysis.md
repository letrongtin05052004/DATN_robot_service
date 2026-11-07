# Independent v2 native diagnostic findings

Completed diagnostic run, not speed acceptance. Read launch log, runner log and finalized exact-boundary measured speed artifact. No control/actions/product edits. Native summaries now shape1/UNKNOWN0; first pointer-guard attempt excluded from analysis.

## Decisive same-call evidence

| Sim now / pose stamp | Measured vx | Native sampled collision-free | Tail>=.30 / tail>=.50 | Interpretation |
|---|---:|---:|---:|---|
|83.187 /83.160|.258|1800/1800|1185/0|Accelerating fast-tail candidates exist before startup stall.|
|84.193 /84.180|.192|1800/1800|312/0|Global post-Cost minimum is itself fast-tail b1239: tail.313, cost.699; bestslow cost.705. CostCritic stage does not explain rejecting fast acceleration.|
|85.195 /85.180|.103|1800/1800|14/0|Bestslow9.673 vs fast9.868, but native Cost delta fast.640 <slow.649; preceding Constraint pre9.228 vs9.024 drives difference.|
|88.208–100.283|approximately0|1800/1800 each|0/0|Established stall has no sustainedfast-tail samples, though143–298 candidates reach.3 at some point. No sampled collision prevents movement; warm-start/noise/objective distribution remains relevant.|
|109.361 /109.340|.569|1212/1800|1210/316|Near-box approach already fast; no reproduced crawl.|
|110.365 /110.360|.590|1777/1800|1776/780|Near-box avoidance has many valid sustainedfast candidates.|
|111.380 /111.360|.590|1800/1800|1799/792|Passing outbound box stays fast.|
|145.196–147.207|.590|1800/1800 each|1799 /783 each|Return box passing likewise fast, no native failure.|

Startup logs explicitly Adam tracks0. At84.2 exact-stamp map pose(7.5917,10.6263,yaw2.5352), speed.1918, goal12.598m. At88.2 pose(7.4121,10.7955,yaw2.1417), speed.0012, goal12.414m. At100.28 pose(7.4116,10.7962,yaw2.0475), speed.0010. Native progress abort then wait/reset recovers101–103. Full collision-free batches throughout stall disprove collision impossibility there; they do not identify later critic or optimizer selection mechanism.

Map joins from finalized rows (nearest within.013s of summary now):109.36=(3.1546,11.1307),110.36=(2.6346,11.3914),111.38=(2.0699,11.5840),145.2=(1.7394,11.5871),146.2=(2.3319,11.5865),147.2=(2.9171,11.5064). These establish box region attribution. Prior early live interpretation142–144 as box center was preliminary; those poses are−.014,.564,1.146m in x, preceding center pass.

No `COSTDIAG FAIL_HEADER` observed in completed log. Historical false-body native failure and slow box approach did not reproduce. Do not generalize absence across runs or claim diagnostic altered behavior causally.

## Gate result and next smallest decision

Both measured intervals have valid coverage: outbound82.11–124.388,2114rows,maxgap.03; Home125.234–161.93,1834rows,maxgap.04; no missing TF. Overall all_speed_pass=false. Outbound audit crawl + straight_window (longest2.18s); Home straight_window (0s). Return restart exemption removed crawl issue in this run. Straight-window failure is path/alignment criterion, not evidence robot physically never drove.5; both logs/odom show long.59 segments. Investigate first-map-plan geometry/frame/alignment before claiming lower-speed objective fixes straight-window.

Principal question: approve next **single final-total observation at existing last Adam critic idle return**, or individual native critic decomposition, before speed objective change? At84.193 Cost-stage optimum already fast-tail, so changing Cost weight is unsupported. A final total comparison must refer same candidate batch (including both MPPI iterations) and retain collision-valid mask identity; no stale index join across invocations.

Native VelocityDeadbandCritic remains smallest configuration option but globally unsigned/full horizon, with reverse/goal/dynamic-braking risks documented separately. Existing signed cruise helper has target.4 and heading cosine>.7; known established startupstall error~.98rad exceeds its eligibility, so naive empty-track extension switches off where recovery is needed. Neither candidate currently supported as complete static fix. No radius/weight sweep or outgoing velocity floor justified.

Partial diagnostic elapsed1.6–5.56ms in sampled records, excluding native parent and representative log emission. No latency equivalence claim.
