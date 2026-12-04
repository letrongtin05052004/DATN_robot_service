"""Tier-2 Autonomous Self-Healing Supervisor package (runs independently of FastAPI web server)."""

from .announcer import Announcer
from .config import ConfigConflictError, SupervisorConfig, load_supervisor_config
from .goal_lease import GoalLeaseManager, OWNER_AI, OWNER_DASHBOARD
from .messages_vi import FAULT_MESSAGES_VI, get_fault_messages
from .recovery_coordinator import RecoveryCoordinator, RecoveryOutcome, RecoveryPort
from .ros_port import SupervisorRosPort
from .shadow_supervisor import ShadowDecision, ShadowSupervisor

__all__ = [
    "Announcer",
    "ConfigConflictError",
    "FAULT_MESSAGES_VI",
    "GoalLeaseManager",
    "OWNER_AI",
    "OWNER_DASHBOARD",
    "RecoveryCoordinator",
    "RecoveryOutcome",
    "RecoveryPort",
    "ShadowDecision",
    "ShadowSupervisor",
    "SupervisorConfig",
    "SupervisorRosPort",
    "get_fault_messages",
    "load_supervisor_config",
]
