#!/usr/bin/env python3
"""Manhattan-World Yaw Corrector (TF: odom_mw -> odom) for Rectangular Hallway SLAM.

Keeps `/odom` completely untouched (so Pi 5 FinalPoseController & Nav2/AMCL are unaffected)
while publishing a gently stabilized `odom_mw -> odom` transform at 20 Hz for `slam_toolbox`
(`odom_frame: odom_mw`). Eliminates slow gyro/wheel heading drift along straight corridors so
90-deg corners stay orthogonal and loop closures snap cleanly without duplicate branches.
"""

from __future__ import annotations

import json
import math
import threading
from typing import Sequence

HALF_PI = math.pi / 2.0


def wrap45(a: float) -> float:
    """Wrap angle `a` (rad) into [-pi/4, +pi/4) (error modulo 90 deg)."""
    return (a + math.pi / 4.0) % HALF_PI - math.pi / 4.0


def dominant_wall_angle(
    ranges: Sequence[float],
    angle_min: float,
    angle_inc: float,
    max_r: float = 10.0,
    gap: int = 2,
    max_index_gap: int = 8,
    max_seg: float = 0.55,
    min_total_len: float = 0.6,
) -> tuple[float | None, float, float]:
    """Estimate dominant wall orientation modulo 90 deg in laser/base frame.

    Weights each nearby collinear segment (gap-apart in valid points, within `max_index_gap`
    bins) by its length L in a 0.5-deg histogram on [0, 90) deg, smooths with a +-2 deg window,
    and returns: (theta_rad in [-pi/4, pi/4), confidence in [0, 1], total_segment_length_m).
    """
    pts = [
        (i, r * math.cos(angle_min + i * angle_inc), r * math.sin(angle_min + i * angle_inc))
        for i, r in enumerate(ranges)
        if math.isfinite(r) and 0.15 < r < max_r
    ]
    hist = [0.0] * 180  # 0.5-deg bins on [0, 90)
    for k in range(len(pts) - gap):
        i, x1, y1 = pts[k]
        j, x2, y2 = pts[k + gap]
        if (j - i) > max_index_gap:
            continue  # reject jump across missing-ray gaps
        seg_len = math.hypot(x2 - x1, y2 - y1)
        if not (0.04 < seg_len < max_seg):
            continue  # reject jump edges / noise
        ang = math.atan2(y2 - y1, x2 - x1) % HALF_PI
        b = int(math.degrees(ang) * 2.0) % 180
        hist[b] += seg_len

    total = sum(hist)
    if total < min_total_len:
        return None, 0.0, total

    sm = [sum(hist[(b + d) % 180] for d in range(-8, 9)) for b in range(180)]  # +-4 deg for RPLIDAR A1 range noise
    pk = max(range(180), key=sm.__getitem__)
    num = 0.0
    den = 0.0
    for d in range(-8, 9):
        w = hist[(pk + d) % 180]
        num += w * (pk + d + 0.5) * 0.5
        den += w
    if den <= 0.0:
        return None, 0.0, total
    theta = wrap45(math.radians(num / den))
    return theta, sm[pk] / total, total


class ManhattanCorrector:
    """Maintains T_mw_odom = [tx, ty, tyaw], rotating around the current robot position
    so robot trajectory in `odom_mw` stays C0-continuous (zero position jumps)."""

    def __init__(
        self,
        gain: float = 0.10,
        max_step_deg: float = 0.25,
        max_err_deg: float = 6.0,
        min_conf: float = 0.45,
        max_wz: float = 0.10,
        init_scans: int = 10,
        recover_max_err_deg: float = 15.0,
        recover_min_scans: int = 15,
        recover_max_std_deg: float = 1.0,
    ) -> None:
        self.t: list[float] = [0.0, 0.0, 0.0]
        self.inited: bool = False
        self.gain = float(gain)
        self.max_step = math.radians(float(max_step_deg))
        self.max_err = math.radians(float(max_err_deg))
        self.min_conf = float(min_conf)
        self.max_wz = float(max_wz)
        self.init_scans = max(1, int(init_scans))
        self.recover_max_err = math.radians(float(recover_max_err_deg))
        self.recover_min_scans = max(2, int(recover_min_scans))
        self.recover_max_std = math.radians(float(recover_max_std_deg))
        self._init_errs: list[float] = []
        self._large_err_buf: list[float] = []
        self.applied: float = 0.0
        self.rejected_count: int = 0
        self.last_err: float = 0.0
        self.last_reason: str = "init"

    def mw_pose(self, ox: float, oy: float, oyaw: float) -> tuple[float, float, float]:
        tx, ty, tyaw = self.t
        c, s = math.cos(tyaw), math.sin(tyaw)
        return tx + c * ox - s * oy, ty + s * ox + c * oy, oyaw + tyaw

    def update(
        self,
        theta_base: float | None,
        conf: float,
        odom_pose: tuple[float, float, float],
        wz: float,
    ) -> float:
        if theta_base is None:
            self.rejected_count += 1
            self.last_reason = "no_walls"
            return 0.0
        if conf < self.min_conf:
            self.rejected_count += 1
            self.last_reason = "low_conf"
            return 0.0
        if abs(wz) > self.max_wz:
            self.rejected_count += 1
            self.last_reason = "turning"
            self._large_err_buf.clear()
            return 0.0

        qx, qy, yaw_mw = self.mw_pose(*odom_pose)
        e = wrap45(yaw_mw + theta_base)
        self.last_err = e

        if not self.inited:
            self._init_errs.append(e)
            if len(self._init_errs) < self.init_scans:
                self.last_reason = f"init_collecting_{len(self._init_errs)}/{self.init_scans}"
                return 0.0
            s_errs = sorted(self._init_errs)
            mid = len(s_errs) // 2
            med_e = s_errs[mid] if len(s_errs) % 2 == 1 else 0.5 * (s_errs[mid - 1] + s_errs[mid])
            d = -med_e
            self.inited = True
            self.last_reason = "init_align"
        else:
            if abs(e) > self.max_err:
                if abs(e) <= self.recover_max_err:
                    if self._large_err_buf and (self._large_err_buf[-1] * e < 0.0):
                        self._large_err_buf.clear()
                    self._large_err_buf.append(e)
                    if len(self._large_err_buf) > self.recover_min_scans:
                        self._large_err_buf.pop(0)
                    if len(self._large_err_buf) >= self.recover_min_scans:
                        mean_e = sum(self._large_err_buf) / len(self._large_err_buf)
                        var_e = sum((x - mean_e) ** 2 for x in self._large_err_buf) / len(self._large_err_buf)
                        if math.sqrt(var_e) < self.recover_max_std:
                            d = max(-self.max_step, min(self.max_step, -self.gain * mean_e))
                            self.last_reason = "recover_large_err"
                        else:
                            self.rejected_count += 1
                            self.last_reason = "max_err"
                            return 0.0
                    else:
                        self.rejected_count += 1
                        self.last_reason = "max_err"
                        return 0.0
                else:
                    self._large_err_buf.clear()
                    self.rejected_count += 1
                    self.last_reason = "max_err"
                    return 0.0
            else:
                self._large_err_buf.clear()
                d = max(-self.max_step, min(self.max_step, -self.gain * e))
                self.last_reason = "ok"

        c, s = math.cos(d), math.sin(d)
        tx, ty, tyaw = self.t
        self.t = [
            qx + c * (tx - qx) - s * (ty - qy),
            qy + s * (tx - qx) + c * (ty - qy),
            tyaw + d,
        ]
        self.applied += d
        return d


def _quat_to_yaw(qz: float, qw: float) -> float:
    return math.atan2(2.0 * qw * qz, 1.0 - 2.0 * qz * qz)


def main() -> None:
    import rclpy
    from geometry_msgs.msg import TransformStamped
    from nav_msgs.msg import Odometry
    from rclpy.duration import Duration
    from rclpy.node import Node
    from rclpy.qos import QoSProfile, ReliabilityPolicy
    from sensor_msgs.msg import LaserScan
    from std_msgs.msg import String
    import tf2_ros

    class ManhattanYawNode(Node):
        def __init__(self) -> None:
            super().__init__("manhattan_yaw_corrector")
            self.declare_parameter("enable", True)
            self.declare_parameter("gain", 0.10)
            self.declare_parameter("max_step_deg", 0.25)
            self.declare_parameter("max_err_deg", 6.0)
            self.declare_parameter("min_conf", 0.45)
            self.declare_parameter("max_wz", 0.10)
            self.declare_parameter("scan_topic", "/scan_filtered")
            self.declare_parameter("odom_topic", "/odom")
            self.declare_parameter("mw_frame", "odom_mw")
            self.declare_parameter("odom_frame", "odom")
            self.declare_parameter("base_frame", "base_footprint")

            self.enable = bool(self.get_parameter("enable").value)
            self.mw_frame = str(self.get_parameter("mw_frame").value)
            self.odom_frame = str(self.get_parameter("odom_frame").value)
            self.base_frame = str(self.get_parameter("base_frame").value)

            self.corrector = ManhattanCorrector(
                gain=float(self.get_parameter("gain").value),
                max_step_deg=float(self.get_parameter("max_step_deg").value),
                max_err_deg=float(self.get_parameter("max_err_deg").value),
                min_conf=float(self.get_parameter("min_conf").value),
                max_wz=float(self.get_parameter("max_wz").value),
            )
            self._lock = threading.Lock()
            self._wz = 0.0
            self._laser_yaw: float | None = None

            self.tf_buffer = tf2_ros.Buffer()
            self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)
            self.tf_broadcaster = tf2_ros.TransformBroadcaster(self)
            self.pub_diag = self.create_publisher(String, "/manhattan/diag", 10)

            scan_qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
            self.create_subscription(
                LaserScan, str(self.get_parameter("scan_topic").value), self._on_scan, scan_qos
            )
            self.create_subscription(
                Odometry, str(self.get_parameter("odom_topic").value), self._on_odom, 20
            )
            self.create_timer(0.05, self._publish_tf)
            self.get_logger().info(
                f"manhattan_yaw_corrector active: {self.mw_frame} -> {self.odom_frame} (enable={self.enable})"
            )

        def _on_odom(self, msg: Odometry) -> None:
            with self._lock:
                self._wz = float(msg.twist.twist.angular.z)

        def _on_scan(self, msg: LaserScan) -> None:
            if not self.enable:
                return
            try:
                tf_ob = self.tf_buffer.lookup_transform(
                    self.odom_frame,
                    self.base_frame,
                    msg.header.stamp,
                    timeout=Duration(seconds=0),
                )
            except Exception:
                return

            if self._laser_yaw is None and msg.header.frame_id:
                try:
                    tf_bl = self.tf_buffer.lookup_transform(
                        self.base_frame,
                        msg.header.frame_id,
                        rclpy.time.Time(),
                    )
                    self._laser_yaw = _quat_to_yaw(
                        float(tf_bl.transform.rotation.z), float(tf_bl.transform.rotation.w)
                    )
                except Exception as exc:
                    self.get_logger().warn(
                        f"TF {self.base_frame}->{msg.header.frame_id} unavailable ({exc}); assuming yaw=0 for this scan"
                    )

            ox = float(tf_ob.transform.translation.x)
            oy = float(tf_ob.transform.translation.y)
            oyaw = _quat_to_yaw(float(tf_ob.transform.rotation.z), float(tf_ob.transform.rotation.w))

            theta_l, conf, total_len = dominant_wall_angle(
                msg.ranges, float(msg.angle_min), float(msg.angle_increment)
            )
            theta_base = wrap45(theta_l + (self._laser_yaw or 0.0)) if theta_l is not None else None

            with self._lock:
                wz = self._wz
                d = self.corrector.update(theta_base, conf, (ox, oy, oyaw), wz)
                diag = {
                    "theta_deg": round(math.degrees(theta_base), 2) if theta_base is not None else None,
                    "conf": round(conf, 3),
                    "total_len_m": round(total_len, 2),
                    "e_deg": round(math.degrees(self.corrector.last_err), 2),
                    "step_deg": round(math.degrees(d), 3),
                    "applied_deg": round(math.degrees(self.corrector.applied), 2),
                    "rejected": self.corrector.rejected_count,
                    "reason": self.corrector.last_reason,
                }
            s = String()
            s.data = json.dumps(diag)
            self.pub_diag.publish(s)

        def _publish_tf(self) -> None:
            with self._lock:
                if not self.corrector.inited:
                    return
                tx, ty, tyaw = self.corrector.t
            tf_msg = TransformStamped()
            tf_msg.header.stamp = self.get_clock().now().to_msg()
            tf_msg.header.frame_id = self.mw_frame
            tf_msg.child_frame_id = self.odom_frame
            tf_msg.transform.translation.x = float(tx)
            tf_msg.transform.translation.y = float(ty)
            tf_msg.transform.translation.z = 0.0
            tf_msg.transform.rotation.z = math.sin(tyaw * 0.5)
            tf_msg.transform.rotation.w = math.cos(tyaw * 0.5)
            self.tf_broadcaster.sendTransform(tf_msg)

    rclpy.init()
    node = ManhattanYawNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
