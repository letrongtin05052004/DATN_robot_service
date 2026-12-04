"""Standalone entrypoint for `python -m cdt14_dashboard.supervisor` (adam-supervisor.service).

Runs ROS 2 executor in a dedicated background spin thread so blocking `send_heal_cmd()` /
`HealAckWaiter` waits in the main tick loop NEVER deadlock `/adam/heal/ack` delivery!
"""

from __future__ import annotations

import signal
import sys
import threading
import time

from .config import ConfigConflictError, load_supervisor_config
from .runtime import SupervisorRuntime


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

    runtime = SupervisorRuntime(
        cfg,
        on_log=lambda src, lv, msg: print(f"[{src}][{lv}] {msg}", flush=True),
    )
    runtime.attach_ros()
    if cfg.act:
        runtime.attach_default_ros_bridge()
    print(
        f"[adam-supervisor] Started in {'ACT' if cfg.act else 'SHADOW'} mode "
        f"(lease_mode={cfg.goal_lease_mode}, topics={len(runtime.wired_topics)})",
        flush=True,
    )

    period = 1.0 / max(0.5, cfg.tick_hz)
    executor = None
    spin_thread = None
    try:
        import rclpy
        from rclpy.executors import MultiThreadedExecutor

        executor = MultiThreadedExecutor(num_threads=2)
        executor.add_node(runtime._node)
        spin_thread = threading.Thread(target=executor.spin, name="adam-sup-ros-spin", daemon=True)
        spin_thread.start()

        while running and rclpy.ok():
            runtime.tick()
            time.sleep(period)
    except KeyboardInterrupt:
        pass
    finally:
        if executor is not None:
            try:
                executor.shutdown()
            except Exception:
                pass
        if spin_thread is not None:
            spin_thread.join(timeout=1.5)
        runtime.shutdown()
        print("[adam-supervisor] Stopped.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
