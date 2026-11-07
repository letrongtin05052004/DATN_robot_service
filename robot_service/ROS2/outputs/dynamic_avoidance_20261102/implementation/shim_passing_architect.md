**Root cause: initial shim heading puts MPPI in a reverse local minimum.**

YAML check: `forward_sampling_distance` is `0.75`, not `.5`.

Chain, from source and logs:

1. **Shim engages only because of the short sample point.** The shim measures path angle at the point `0.75` m ahead. The curved Home departure bends about 45° there, so the angle is `.53`, just over `angular_dist_threshold: 0.50`. The shim rotates to `-.53`, toward the side opposite the committed lane (side `+1` needs `+y`).
2. **The same path over 1.5 m is shallow.** Your critic chord (`b=30` points, about 1.5 m) is the raw `(.95,-.32)` from test `StoppedChordSnapsToDominantMapCardinal`. That is about `-.33` rad, below `.50`. Sampled at 1.5 m, the shim never engages, MPPI starts at yaw 0, and you get the Round5 start conditions with Round8 thresholds kept.
3. **Why it spins instead of recovering.** From yaw `-.53`, reaching the `+y` lane forward means turning left about 2 rad against PathAlign, PathAngle, and the heading term. A cheaper sample family exists: yaw toward `-π/2` and reverse at `vx_min: -0.1`. Facing `-y` and backing up moves `+y`. The logs match this:
   - endpoint `x` `-.06`, endpoint `y` `+.11` (backward drift into `+y`)
   - yaw marches `-.96`, `-1.35`, `-1.66`, `-1.92`
   - near-zero speed

   The warmstart locks this in. The overshoot and side terms did not cause it. They only make the forward-left family pricier while yaw is wrong.
4. **Threshold changes (`.35`/`.25`) make it worse.** They engage the shim on even smaller angles. Reverting the shim to `1.0`/`.35` re-breaks crossing startup.

**One change:**

```yaml
      forward_sampling_distance: 1.5
```

Keep `angular_dist_threshold: 0.50`, `angular_disengage_threshold: 0.15`, the critics, and the footprint unchanged.

**Why safe:** this only moves the shim's lookahead point, so no algorithm changes. A crossing start with a real turn of more than 0.5 rad still triggers the rotation, because a sharp turn stays sharp at 1.5 m. A gently curving departure no longer pre-rotates against the lane.

**Verify next run:**
- Opposing case: no shim rotation at Home, MPPI best yaw stays near 0 then turns positive, endpoint `y` grows toward `+.8` relative to the body.
- Crossing case: shim still engages. Check the startup log.

Skipped: `vx_min: 0.0`, which removes the reverse escape. Add it only if the reverse-crab still appears with the shim off. Not in this run, to keep one variable.