# Settle-anchor review

**Spec verdict: PASS for production formula and wiring. Quality verdict: FAIL for current new test fixtures; correct tests before acceptance.** Read-only source review; no source/test edits and no test execution. `settle_final_test.log` records package test failure but does not identify individual assertions, so findings below derive from source/math, not a fresh run.

Production `predictive_gap.hpp:152–159` uses `dt=clamp(now-last,0,.5)`, `alpha=1-exp(-dt/.5)` and a convex update toward `-sr*px+cr*py`. Tau is .5 s; front must exceed 2 m; invalid/nonfinite input, zero dt and rewind do not move anchor. Only anchor changes. `predictive_critic.cpp:101–107` correctly settles before `prepare`/`touch` overwrite `last`, using live relative front projected onto committed axis. Reset discards anchor. Existing live probe (`:135`), physical predicted gap (`:229`), crossing scan (`:194`) and critical/collision behavior retain live data. No production formula/order correction warranted.

For constant target -.52 and initial -.68, solution is `anchor=-.52-.16*exp(-t/.5)` until capped steps intervene. Anchor increases toward -.52; it never falls below -.68. A capped .5 s step uses exponent `-1`, giving approximately -.5788607106. Residual at 1 s is .0216536453; at 2 s .0029305022.

Required test corrections in `test_predictive_gap.cpp`:

- Lines 871 and 883: change `-.52+.16*exp(...)` to `-.52-.16*exp(...)`, retaining exponents -4 and -2 respectively.
- Line 892: expected value must be `-.68+.16*(1.-std::exp(-1.))`; current exponent -.5 incorrectly treats tau as 1 s. Long-gap helper-only clamp test is valid without `prepare`; real stale epochs are removed/reset by critic.
- Line 917: expected value must also be `-.68+.16*(1.-std::exp(-1.))`. Current expression uses both wrong starting anchor and exponent. Keep assertions proving other fields, including `last`, remain unchanged.
- Lines 928, 958 and 964: replace `EXPECT_LT(anchor,-.68)` with `EXPECT_GT(anchor,-.68)` for corresponding `s`, `goal`, `ttl` variables. Existing reset expectations remain correct.
- Ordering test lines 974–982: replace all four time arguments `1.` with `.1` (before settle, before prepare, after prepare, after settle; four calls total), and replace both `EXPECT_LT(before.anchor,-.68)` with `EXPECT_GT`. At current time 1 s, `.6` TTL expires, making both `EXPECT_TRUE(prepare(...))` invalid and clearing before anchor; this does not test ordering. With .1 s, before-path moves and remains valid; after-path remains valid but has dt=0 and freezes.

Fixture improvement, not a production bug: retreat loop line 909 calls settle repeatedly without advancing `last`. Add `prepare(.05,0.,0.,false,.6)` after near sample, then `prepare(t,0.,0.,false,.6)` after each far settle. Each .5 s interval remains inside TTL and resulting residual remains `.16*exp(-3)<.01`. This mirrors actual critic lifecycle rather than relying on repeated clamping from timestamp zero.

Minor documentation drift: existing comments near `predictive_critic.cpp:110–114` and `predictive_gap.hpp:204–209` still say anchor is fixed for whole commit. Clarify far settling/near freeze when convenient; behavior itself matches requested exception. Architect note claiming .5 s cap never binds under .6 s TTL is inaccurate: valid .5–.6 s intervals do hit cap. Source correctly retains cap.

Acceptance remains pending corrected fixtures and actual passing verification by parent workflow. No evidence here warrants altering algorithms, safety terms, tau, cap or freeze boundary.
