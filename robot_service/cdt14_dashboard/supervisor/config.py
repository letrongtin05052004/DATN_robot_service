"""Configuration & fail-fast flag validation for adam-supervisor.service."""

from __future__ import annotations

from dataclasses import dataclass
import os
from typing import Mapping


class ConfigConflictError(RuntimeError):
    """Raised when mutually exclusive self-healing flags are enabled simultaneously."""


def _env_bool(env: Mapping[str, str], name: str, default: bool = False) -> bool:
    raw = env.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes")


@dataclass(frozen=True)
class SupervisorConfig:
    enable: bool = False
    act: bool = False
    goal_lease_mode: str = "off"
    restart_nav2: bool = False
    vpr_reinit: bool = False
    announce: bool = False
    mqtt_host: str = "100.76.109.87"
    mqtt_port: int = 1883
    tick_hz: float = 2.0


def load_supervisor_config(env: Mapping[str, str] | None = None) -> SupervisorConfig:
    e = os.environ if env is None else env
    act = _env_bool(e, "ADAM_SUPERVISOR_ACT", False)
    local_standalone = _env_bool(e, "ADAM_HEAL_PI_STANDALONE_RELEASE", False)
    if act and local_standalone:
        raise ConfigConflictError(
            "ADAM_SUPERVISOR_ACT=true cannot be combined with ADAM_HEAL_PI_STANDALONE_RELEASE=true"
        )
    lease_mode = str(e.get("ADAM_GOAL_LEASE_MODE", "off")).strip().lower()
    if lease_mode not in ("off", "advisory", "enforce"):
        lease_mode = "off"
    return SupervisorConfig(
        enable=_env_bool(e, "ADAM_SUPERVISOR_ENABLE", False),
        act=act,
        goal_lease_mode=lease_mode,
        restart_nav2=_env_bool(e, "ADAM_SUPERVISOR_RESTART_NAV2", False),
        vpr_reinit=_env_bool(e, "ADAM_SUPERVISOR_VPR_REINIT", False),
        announce=_env_bool(e, "ADAM_SUPERVISOR_ANNOUNCE", False),
        mqtt_host=str(e.get("CDT14_MQTT_HOST", "100.76.109.87")),
        mqtt_port=int(e.get("CDT14_MQTT_PORT", "1883")),
    )
