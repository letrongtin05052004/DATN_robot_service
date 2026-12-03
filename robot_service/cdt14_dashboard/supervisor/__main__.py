"""Standalone entrypoint for `python -m cdt14_dashboard.supervisor` (adam-supervisor.service)."""

from __future__ import annotations

import signal
import sys
import time

from .config import ConfigConflictError, load_supervisor_config
from .shadow_supervisor import ShadowSupervisor


def main() -> int:
    try:
        cfg = load_supervisor_config()
    except ConfigConflictError as exc:
        print(f"[adam-supervisor] FATAL CONFIG CONFLICT: {exc}", file=sys.stderr, flush=True)
        return 2

    if not cfg.enable:
        print("[adam-supervisor] ADAM_SUPERVISOR_ENABLE=false — exiting cleanly (idle).", flush=True)
        return 0

    running = True

    def _stop(_sig: int, _frame: object) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    sup = ShadowSupervisor(
        cfg,
        on_log=lambda src, lv, msg: print(f"[{src}][{lv}] {msg}", flush=True),
    )
    print(
        f"[adam-supervisor] Started in {'ACT' if cfg.act else 'SHADOW'} mode "
        f"(lease_mode={cfg.goal_lease_mode}, mqtt={cfg.mqtt_host}:{cfg.mqtt_port})",
        flush=True,
    )
    period = 1.0 / max(0.5, cfg.tick_hz)
    while running:
        time.sleep(period)
    print(f"[adam-supervisor] Stopped (total shadow decisions={len(sup.decisions)}).", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
