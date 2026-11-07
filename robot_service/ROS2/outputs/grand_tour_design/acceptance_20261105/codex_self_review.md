# Codex self-review pending post-Claude fix pass
- Verify M2 person clearance over all observed presence, not only actor event windows (before-trigger / after-clear still matters).
- Locked circle_clearance uses half-width .26, but actual audit footprint width .53 (half .265); strict floor should use exact .265 or conservative inflation. Locked function still reports unchanged semantics for diagnostics.
- Ensure all actor streams ready before first goal; do not create spurious missing telemetry at startup.
- Confirm immutable manifest itself cannot be replaced between rounds: retain initial manifest digest and compare it, in addition to source hashes.
