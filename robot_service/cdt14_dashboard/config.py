"""Configuration loader for CDT14 Dashboard (TOML + env overrides)."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import tomllib
from typing import Literal, Mapping

Role = Literal["OPERATOR", "VIEWER"]

PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_TOML_PATH = PACKAGE_DIR / "cdt14.toml"
DEFAULT_VAR_DIR = PACKAGE_DIR / "var"

# Spec §4.7 exact STALE thresholds (seconds) — errata: esp32 via 5Hz /adam/telemetry
DEFAULT_STALE_THRESHOLDS_S: dict[str, float] = {
    "esp32": 0.60,
    "odom": 0.50,
    "scan": 1.00,
    "tf": 0.50,
    "amcl": 5.00,
    "battery": 5.00,
    "pi5": 10.00,
    "vision": 3.00,
    "audio": 15.00,
    "ai": 3.00,
}

DEFAULT_WARN_THRESHOLDS_S: dict[str, float] = {
    "esp32": 0.40,
    "odom": 0.10,
    "scan": 0.25,
    "tf": 0.15,
    "amcl": 5.00,
    "battery": 2.00,
    "pi5": 6.00,
    "vision": 1.50,
    "audio": 10.00,
    "ai": 2.00,
}


@dataclass(frozen=True)
class UserAccount:
    username: str
    password_hash: str
    role: Role


@dataclass(frozen=True)
class AppConfig:
    bind_host: str = "0.0.0.0"
    bind_port: int = 8080
    tls: bool = False
    mock: bool = True
    read_only: bool = False
    var_dir: Path = DEFAULT_VAR_DIR
    users: dict[str, UserAccount] = field(default_factory=dict)
    allowed_origins: tuple[str, ...] = ()
    allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost", "::1")
    # Safety & session constants from Spec §3.3, §4.2, §4.4, §4.5
    vx_min: float = -0.15
    vx_max: float = 0.50
    wz_min: float = -0.85
    wz_max: float = 0.85
    deadman_timeout_s: float = 0.30
    watchdog_hz: float = 20.0
    watchdog_zero_tail_packets: int = 10
    lease_ttl_s: float = 10.0
    auto_cancel_on_operator_loss_s: float = 5.0
    session_idle_s: float = 30 * 60.0
    session_absolute_s: float = 8 * 3600.0
    backup_dashboard_host: str = "127.0.0.1"
    backup_dashboard_port: int = 8899
    stale_thresholds_s: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_STALE_THRESHOLDS_S))
    warn_thresholds_s: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_WARN_THRESHOLDS_S))
    internal_token: str = ""
    mqtt_host: str = "192.168.1.121"
    mqtt_port: int = 1883
    ai_backend_url: str = "http://127.0.0.1:8008"
    pi_camera_url: str = "http://192.168.1.175:8090"
    auto_manage_nav: bool = False
    spine_host: str = "192.168.1.121"
    nav_map_path: str = "/home/tinle/DATN/robot_service/ROS2/maps/lab_square_map.yaml"
    nav_systemd_unit: str = ""


def _parse_bind(bind_value: str) -> tuple[str, int]:
    if ":" in bind_value:
        host, port_s = bind_value.rsplit(":", 1)
        return host.strip() or "0.0.0.0", int(port_s)
    return bind_value.strip() or "0.0.0.0", 8080


def _parse_users_mapping(raw: Mapping[str, Mapping[str, str]]) -> dict[str, UserAccount]:
    users: dict[str, UserAccount] = {}
    for uname, info in raw.items():
        role = str(info.get("role", "")).upper()
        pw_hash = str(info.get("hash", "")).strip()
        if role not in ("OPERATOR", "VIEWER"):
            raise ValueError(f"Invalid role for user {uname!r}: {role!r}")
        if not pw_hash:
            raise ValueError(f"Missing password hash for user {uname!r}")
        users[uname] = UserAccount(username=uname, password_hash=pw_hash, role=role)  # type: ignore[arg-type]
    return users


def load_config(
    toml_path: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> AppConfig:
    """Load AppConfig from cdt14.toml and apply environment variable overrides."""
    environ = os.environ if env is None else env
    path = toml_path if toml_path is not None else Path(environ.get("CDT14_CONFIG", str(DEFAULT_TOML_PATH)))

    toml_data: dict = {}
    if path.exists():
        with path.open("rb") as fh:
            toml_data = tomllib.load(fh)

    server_cfg = toml_data.get("server", {})
    bind_str = environ.get("CDT14_BIND", str(server_cfg.get("bind", "0.0.0.0:8080")))
    bind_host, bind_port = _parse_bind(bind_str)

    tls_env = environ.get("CDT14_TLS")
    tls = (tls_env == "1") if tls_env is not None else bool(server_cfg.get("tls", False))

    mock_env = environ.get("CDT14_MOCK")
    mock = (mock_env != "0") if mock_env is not None else bool(server_cfg.get("mock", True))

    ro_env = environ.get("CDT14_READ_ONLY")
    read_only = (ro_env == "1") if ro_env is not None else bool(server_cfg.get("read_only", False))

    var_dir = Path(environ.get("CDT14_VAR_DIR", str(DEFAULT_VAR_DIR)))

    users: dict[str, UserAccount] = {}
    if "users" in toml_data and isinstance(toml_data["users"], dict):
        users = _parse_users_mapping(toml_data["users"])

    users_json = environ.get("CDT14_USERS_JSON", "").strip()
    if users_json:
        users = _parse_users_mapping(json.loads(users_json))

    origins_raw = environ.get("CDT14_ALLOWED_ORIGINS", "")
    if origins_raw.strip():
        allowed_origins = tuple(o.strip().rstrip("/") for o in origins_raw.split(",") if o.strip())
    else:
        allowed_origins = tuple(
            str(o).strip().rstrip("/") for o in server_cfg.get("allowed_origins", []) if str(o).strip()
        )

    hosts_raw = environ.get("CDT14_ALLOWED_HOSTS", "")
    if hosts_raw.strip():
        allowed_hosts = tuple(h.strip().lower() for h in hosts_raw.split(",") if h.strip())
    else:
        cfg_hosts = server_cfg.get("allowed_hosts")
        if cfg_hosts:
            allowed_hosts = tuple(str(h).strip().lower() for h in cfg_hosts if str(h).strip())
        else:
            allowed_hosts = ("127.0.0.1", "localhost", "::1")

    lease_ttl_s = float(environ.get("CDT14_LEASE_TTL_S", str(server_cfg.get("lease_ttl_s", 10.0))))
    auto_cancel_s = float(
        environ.get("CDT14_AUTO_CANCEL_LOSS_S", str(server_cfg.get("auto_cancel_on_operator_loss_s", 5.0)))
    )

    mqtt_host = environ.get("CDT14_MQTT_HOST", "192.168.1.121")
    auto_nav_env = environ.get("CDT14_AUTO_MANAGE_NAV")
    if auto_nav_env is not None:
        auto_manage_nav = auto_nav_env == "1"
    else:
        auto_manage_nav = (not mock) and (not read_only) and bool(server_cfg.get("auto_manage_nav", True))

    return AppConfig(
        bind_host=bind_host,
        bind_port=bind_port,
        tls=tls,
        mock=mock,
        read_only=read_only,
        var_dir=var_dir,
        users=users,
        allowed_origins=allowed_origins,
        allowed_hosts=allowed_hosts,
        lease_ttl_s=lease_ttl_s,
        auto_cancel_on_operator_loss_s=auto_cancel_s,
        internal_token=environ.get("CDT14_INTERNAL_TOKEN", ""),
        mqtt_host=mqtt_host,
        mqtt_port=int(environ.get("CDT14_MQTT_PORT", "1883")),
        ai_backend_url=environ.get("CDT14_AI_URL", "http://127.0.0.1:8008").rstrip("/"),
        pi_camera_url=environ.get("CDT14_PI_CAMERA_URL", "http://192.168.1.175:8090").rstrip("/"),
        auto_manage_nav=auto_manage_nav,
        spine_host=environ.get("CDT14_SPINE_HOST", mqtt_host),
        nav_map_path=environ.get(
            "CDT14_NAV_MAP",
            "/home/tinle/DATN/robot_service/ROS2/maps/lab_square_map.yaml",
        ),
        nav_systemd_unit=environ.get("CDT14_NAV_SYSTEMD_UNIT", "").strip(),
    )
