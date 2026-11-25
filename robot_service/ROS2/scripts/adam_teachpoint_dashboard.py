#!/usr/bin/env python3
"""Web Dashboard for Arrow-Key Teleop, Map Saving, Teachpoint Recording & Hybrid-B2 Goal Dispatch."""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped, Twist
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import Odometry
import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from std_msgs.msg import String
from std_srvs.srv import Trigger
import tf2_ros
import yaml

MAP_DIR = Path("/home/tinle/DATN/robot_service/ROS2/maps")
CFG_DIR = Path("/home/tinle/DATN/robot_service/ROS2/src/adam_bringup/config")

HTML_PAGE = """<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<title>ADAM Control & Teachpoint Dashboard</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 20px; }
  .wrap { max-width: 900px; margin: 0 auto; }
  h1 { font-size: 22px; margin-bottom: 6px; color: #38bdf8; }
  .sub { color: #94a3b8; font-size: 13px; margin-bottom: 18px; }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  .card { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 16px; }
  .dpad { display: grid; grid-template-columns: repeat(3, 68px); gap: 8px; justify-content: center; margin: 12px 0; }
  .key { height: 60px; border-radius: 10px; border: 1px solid #475569; background: #0f172a; color: #f8fafc; font-size: 22px; font-weight: 700; cursor: pointer; user-select: none; display: flex; align-items: center; justify-content: center; }
  .key.active { background: #0284c7; border-color: #38bdf8; transform: scale(0.96); }
  .key.stop { background: #991b1b; border-color: #ef4444; font-size: 13px; }
  .row { display: flex; gap: 8px; align-items: center; margin-top: 10px; flex-wrap: wrap; }
  button.btn { background: #0284c7; color: #fff; border: none; border-radius: 8px; padding: 9px 14px; font-weight: 600; cursor: pointer; }
  button.btn.green { background: #059669; }
  button.btn.amber { background: #d97706; }
  button.btn.red { background: #dc2626; }
  button.btn:hover { filter: brightness(1.1); }
  input[type=text], input[type=range] { background: #0f172a; color: #f8fafc; border: 1px solid #475569; border-radius: 6px; padding: 7px 10px; }
  .stat { font-family: ui-monospace, monospace; font-size: 12.5px; background: #0f172a; padding: 10px; border-radius: 8px; line-height: 1.55; }
  #log { font-family: ui-monospace, monospace; font-size: 12px; color: #cbd5e1; background: #0f172a; padding: 10px; border-radius: 8px; min-height: 110px; max-height: 210px; overflow-y: auto; white-space: pre-wrap; margin-top: 12px; }
</style>
</head>
<body>
<div class="wrap">
  <h1>ROBOT ADAM — Điều Khiển Tay & Chạy Thử Teachpoint (Lai B2)</h1>
  <div class="sub">Dùng <b>4 phím mũi tên (↑ ↓ ← →)</b> hoặc <b>W A S D</b> để lái tay. Dùng bảng bên phải để bấm gọi xe tự hành tới <b>home / diem_1 / diem_2</b>.</div>
  <div class="grid">
    <div class="card">
      <h3>1. Điều khiển Bằng Phím Hướng</h3>
      <div class="dpad">
        <div></div>
        <div class="key" id="k-up" onmousedown="pressKey('up')" onmouseup="releaseAll()" onmouseleave="releaseAll()">↑</div>
        <div></div>
        <div class="key" id="k-left" onmousedown="pressKey('left')" onmouseup="releaseAll()" onmouseleave="releaseAll()">←</div>
        <div class="key stop" id="k-stop" onclick="stopNow()">STOP</div>
        <div class="key" id="k-right" onmousedown="pressKey('right')" onmouseup="releaseAll()" onmouseleave="releaseAll()">→</div>
        <div></div>
        <div class="key" id="k-down" onmousedown="pressKey('down')" onmouseup="releaseAll()" onmouseleave="releaseAll()">↓</div>
        <div></div>
      </div>
      <div class="row">
        <label>Tốc độ thẳng: <b id="v_lbl">0.30</b> m/s</label>
        <input type="range" id="v_lin" min="0.15" max="0.50" step="0.05" value="0.30" oninput="v_lbl.textContent=Number(this.value).toFixed(2)">
      </div>
      <div class="row">
        <label>Tốc độ xoay: <b id="w_lbl">0.45</b> rad/s</label>
        <input type="range" id="v_ang" min="0.25" max="0.80" step="0.05" value="0.45" oninput="w_lbl.textContent=Number(this.value).toFixed(2)">
      </div>
    </div>
    <div class="card">
      <h3>2. Trạng thái & Chạy Tới Điểm Đã Dạy</h3>
      <div class="stat" id="state">Đang kết nối ROS 2...</div>
      <div class="row" style="margin-top:12px;">
        <button class="btn green" onclick="goWp('home')">Chạy về HOME</button>
        <button class="btn" onclick="goWp('diem_1')">Đi DIEM_1</button>
        <button class="btn" onclick="goWp('diem_2')">Đi DIEM_2</button>
        <button class="btn red" onclick="cancelNav()">Hủy (CANCEL)</button>
      </div>
      <hr style="border-color:#334155; margin:12px 0;">
      <div class="row">
        <input type="text" id="map_name" value="lab_square_map" style="width:140px;">
        <button class="btn amber" onclick="saveMap()">Lưu Map</button>
      </div>
      <div class="row">
        <input type="text" id="wp_name" value="home" placeholder="Tên điểm" style="width:140px;">
        <button class="btn" onclick="saveWp()">Lưu Teachpoint</button>
      </div>
    </div>
  </div>
  <div id="log">Sẵn sàng. Bạn có thể lái tay bằng phím mũi tên hoặc bấm nút Chạy về HOME / Đi DIEM_1 / Đi DIEM_2!</div>
</div>
<script>
const held = new Set();
function logMsg(t) {
  const el = document.getElementById('log');
  el.textContent = new Date().toLocaleTimeString() + ' | ' + t + '\\n' + el.textContent;
}
function computeTwist() {
  const vMax = parseFloat(document.getElementById('v_lin').value);
  const wMax = parseFloat(document.getElementById('v_ang').value);
  let vx = 0, wz = 0;
  if (held.has('up')) vx += vMax;
  if (held.has('down')) vx -= vMax;
  if (held.has('left')) wz += wMax;
  if (held.has('right')) wz -= wMax;
  document.getElementById('k-up').classList.toggle('active', held.has('up'));
  document.getElementById('k-down').classList.toggle('active', held.has('down'));
  document.getElementById('k-left').classList.toggle('active', held.has('left'));
  document.getElementById('k-right').classList.toggle('active', held.has('right'));
  return {vx, wz};
}
function sendTwist() {
  const {vx, wz} = computeTwist();
  fetch('/api/cmd', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({vx, wz})}).catch(()=>{});
}
function pressKey(k) { held.add(k); sendTwist(); }
function releaseAll() { held.clear(); sendTwist(); }
function stopNow() { held.clear(); sendTwist(); cancelNav(); logMsg('STOP!'); }
const keyMap = {ArrowUp:'up', ArrowDown:'down', ArrowLeft:'left', ArrowRight:'right', w:'up', s:'down', a:'left', d:'right', W:'up', S:'down', A:'left', D:'right'};
window.addEventListener('keydown', e => {
  if (document.activeElement.tagName === 'INPUT' && document.activeElement.type === 'text') return;
  if (e.code === 'Space') { e.preventDefault(); stopNow(); return; }
  const k = keyMap[e.key];
  if (k) { e.preventDefault(); if (!held.has(k)) { held.add(k); sendTwist(); } }
});
window.addEventListener('keyup', e => {
  const k = keyMap[e.key];
  if (k) { held.delete(k); sendTwist(); }
});
window.addEventListener('blur', releaseAll);
setInterval(() => { if (held.size > 0) sendTwist(); }, 100);
setInterval(async () => {
  try {
    const r = await fetch('/api/status');
    const d = await r.json();
    document.getElementById('state').innerHTML =
      `Odom: (${d.odom_x.toFixed(3)}, ${d.odom_y.toFixed(3)}) yaw=${d.odom_yaw_deg.toFixed(1)}°<br>` +
      `Map Pose: (${d.map_x.toFixed(3)}, ${d.map_y.toFixed(3)}) yaw=${d.map_yaw_deg.toFixed(1)}° [${d.map_src}]<br>` +
      `Nav: <b>${d.nav_state}</b> | Cmd: vx=${d.vx.toFixed(2)}, wz=${d.wz.toFixed(2)}`;
  } catch (e) {}
}, 250);
async function goWp(name) {
  logMsg('Gửi lệnh đi tới [' + name + '] (Nav2 -> FinalPoseController)...');
  const r = await fetch('/api/goto', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({name})});
  const d = await r.json();
  logMsg(d.ok ? d.msg : ('Lỗi: ' + d.msg));
}
async function cancelNav() {
  const r = await fetch('/api/cancel', {method:'POST'});
  const d = await r.json();
  logMsg('Đã hủy lệnh điều hướng.');
}
async function saveMap() {
  const name = document.getElementById('map_name').value.trim() || 'lab_square_map';
  const r = await fetch('/api/save_map', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({name})});
  const d = await r.json();
  logMsg(d.ok ? ('Đã lưu map: ' + d.msg) : ('Lỗi lưu map: ' + d.msg));
}
async function saveWp() {
  const name = document.getElementById('wp_name').value.trim();
  if (!name) return;
  const r = await fetch('/api/save_wp', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({name})});
  const d = await r.json();
  logMsg(d.ok ? ('Đã lưu Teachpoint [' + name + ']: ' + d.msg) : ('Lỗi: ' + d.msg));
}
</script>
</body>
</html>
"""


class DashboardNode(Node):
    def __init__(self) -> None:
        super().__init__("adam_teachpoint_dashboard")
        self.pub_cmd = self.create_publisher(Twist, "/cmd_vel", 10)
        self.pub_final = self.create_publisher(PoseStamped, "/adam/final_goal", 10)
        self.cancel_final_cli = self.create_client(Trigger, "/adam/cancel_final")
        self.nav_cli = ActionClient(self, NavigateToPose, "navigate_to_pose")

        self.tf_buffer = tf2_ros.Buffer()
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)
        self.lock = threading.Lock()
        self.vx = 0.0
        self.wz = 0.0
        self.last_cmd_ts = 0.0
        self.teleop_active = False
        self.odom_pose = (0.0, 0.0, 0.0)
        self.odom_vel = (0.0, 0.0)
        self.amcl_pose: tuple[float, float, float, float, float] | None = None
        self.nav_state = "IDLE"
        self.final_status_event = threading.Event()
        self.last_final_status: dict[str, Any] | None = None
        self._nav_cancel_event = threading.Event()
        self._active_goal_handle = None

        self.create_subscription(Odometry, "/odom", self._on_odom, 20)
        amcl_qos = QoSProfile(
            depth=1,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )
        self.create_subscription(PoseWithCovarianceStamped, "/amcl_pose", self._on_amcl, amcl_qos)
        self.create_subscription(String, "/adam/final_status", self._on_final_status, 10)
        self.create_timer(0.05, self._publish_loop)

    def _on_odom(self, msg: Odometry) -> None:
        q = msg.pose.pose.orientation
        yaw = math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))
        with self.lock:
            self.odom_pose = (msg.pose.pose.position.x, msg.pose.pose.position.y, yaw)
            self.odom_vel = (msg.twist.twist.linear.x, msg.twist.twist.angular.z)

    def _on_amcl(self, msg: PoseWithCovarianceStamped) -> None:
        q = msg.pose.pose.orientation
        yaw = math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))
        cov = msg.pose.covariance
        with self.lock:
            self.amcl_pose = (msg.pose.pose.position.x, msg.pose.pose.position.y, yaw, float(cov[0]), float(cov[7]))

    def _on_final_status(self, msg: String) -> None:
        try:
            st = json.loads(msg.data)
            if st.get("status") in ("DONE", "FAIL"):
                self.last_final_status = st
                self.final_status_event.set()
        except Exception:
            pass

    def set_cmd(self, vx: float, wz: float) -> None:
        with self.lock:
            self.vx = float(vx)
            self.wz = float(wz)
            self.last_cmd_ts = time.monotonic()
            self.teleop_active = abs(vx) > 1e-4 or abs(wz) > 1e-4

    def _publish_loop(self) -> None:
        with self.lock:
            stale = (time.monotonic() - self.last_cmd_ts) > 0.35
            if not self.teleop_active and stale:
                return
            vx = 0.0 if stale else self.vx
            wz = 0.0 if stale else self.wz
            if stale:
                self.teleop_active = False
        msg = Twist()
        msg.linear.x = vx
        msg.angular.z = wz
        self.pub_cmd.publish(msg)

    def get_map_pose(self) -> tuple[float, float, float, str, list[float]]:
        try:
            tf = self.tf_buffer.lookup_transform("map", "base_footprint", rclpy.time.Time())
            t = tf.transform.translation
            q = tf.transform.rotation
            yaw = math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))
            cov = [0.0, 0.0]
            with self.lock:
                if self.amcl_pose is not None:
                    cov = [round(self.amcl_pose[3], 5), round(self.amcl_pose[4], 5)]
            return float(t.x), float(t.y), yaw, "map->base_footprint", cov
        except Exception:
            with self.lock:
                if self.amcl_pose is not None:
                    return self.amcl_pose[0], self.amcl_pose[1], self.amcl_pose[2], "amcl_pose", [round(self.amcl_pose[3], 5), round(self.amcl_pose[4], 5)]
                return self.odom_pose[0], self.odom_pose[1], self.odom_pose[2], "odom_only", [0.0, 0.0]

    def cancel_all(self) -> None:
        self._nav_cancel_event.set()
        if self._active_goal_handle is not None:
            try:
                self._active_goal_handle.cancel_goal_async()
            except Exception:
                pass
        if self.cancel_final_cli.service_is_ready():
            self.cancel_final_cli.call_async(Trigger.Request())
        self.nav_state = "CANCELED"

    def run_hybrid_b2_goto(self, wp_name: str) -> None:
        wp_file = CFG_DIR / "lab_square_waypoints.yaml"
        doc = yaml.safe_load(wp_file.read_text(encoding="utf-8"))
        wp = doc.get("waypoints", {}).get(wp_name)
        if not wp:
            self.nav_state = f"UNKNOWN:{wp_name}"
            return
        tx, ty, tyaw = [float(v) for v in wp["pose"]]
        self._nav_cancel_event.clear()
        self.nav_state = f"NAV2->{wp_name}"

        if not self.nav_cli.wait_for_server(timeout_sec=3.0):
            self.nav_state = "NAV2_UNAVAILABLE"
            return

        goal = NavigateToPose.Goal()
        goal.pose.header.frame_id = "map"
        goal.pose.header.stamp = self.get_clock().now().to_msg()
        goal.pose.pose.position.x = tx
        goal.pose.pose.position.y = ty
        goal.pose.pose.orientation.z = math.sin(tyaw * 0.5)
        goal.pose.pose.orientation.w = math.cos(tyaw * 0.5)

        send_fut = self.nav_cli.send_goal_async(goal)
        while not send_fut.done() and not self._nav_cancel_event.is_set():
            time.sleep(0.05)
        if self._nav_cancel_event.is_set():
            return
        gh = send_fut.result()
        if not gh or not gh.accepted:
            self.nav_state = f"REJECTED:{wp_name}"
            return
        self._active_goal_handle = gh
        res_fut = gh.get_result_async()
        while not res_fut.done() and not self._nav_cancel_event.is_set():
            time.sleep(0.05)
        self._active_goal_handle = None
        if self._nav_cancel_event.is_set():
            return
        res = res_fut.result()
        if res.status != GoalStatus.STATUS_SUCCEEDED:
            self.nav_state = f"NAV2_FAIL:{wp_name}({res.status})"
            return

        # Wait >= 0.35s for robot to settle completely before handing off to Pi 5 FinalPoseController
        self.nav_state = f"SETTLE->{wp_name}"
        t_still = None
        t_wait0 = time.monotonic()
        while (time.monotonic() - t_wait0) < 3.0 and not self._nav_cancel_event.is_set():
            with self.lock:
                vx, wz = self.odom_vel
            if abs(vx) < 0.02 and abs(wz) < 0.04:
                if t_still is None:
                    t_still = time.monotonic()
                elif (time.monotonic() - t_still) >= 0.35:
                    break
            else:
                t_still = None
            time.sleep(0.03)
        if self._nav_cancel_event.is_set():
            return

        # Hand off to Pi 5 50Hz FinalPoseController (with up to 1 AMCL post-settle refine pass)
        for attempt in range(2):
            if self._nav_cancel_event.is_set():
                return
            self.nav_state = f"FINAL_PI5->{wp_name}" if attempt == 0 else f"REFINE_PI5->{wp_name}"
            self.final_status_event.clear()
            self.last_final_status = None
            fgoal = PoseStamped()
            fgoal.header.frame_id = "map"
            fgoal.header.stamp = self.get_clock().now().to_msg()
            fgoal.pose.position.x = tx
            fgoal.pose.position.y = ty
            fgoal.pose.orientation.z = math.sin(tyaw * 0.5)
            fgoal.pose.orientation.w = math.cos(tyaw * 0.5)
            self.pub_final.publish(fgoal)

            if not (self.final_status_event.wait(timeout=22.0) and self.last_final_status):
                self.nav_state = f"FINAL_TIMEOUT@{wp_name}"
                return
            st = self.last_final_status
            if st.get("status") != "DONE":
                self.nav_state = f"FAIL@{wp_name}({st.get('reason', '?')})"
                return

            # Let AMCL settle 0.4s and measure actual map-frame residual
            time.sleep(0.40)
            if self._nav_cancel_event.is_set():
                return
            mx, my, myaw, _, _ = self.get_map_pose()
            dist_m = math.hypot(mx - tx, my - ty)
            dyaw_deg = math.degrees(math.atan2(math.sin(myaw - tyaw), math.cos(myaw - tyaw)))
            if attempt == 0 and (0.025 < dist_m < 0.25 or abs(dyaw_deg) > 1.5):
                continue
            self.nav_state = f"DONE@{wp_name}(dist={dist_m*100:.1f}cm, yaw={dyaw_deg:+.1f}°)"
            return


def make_handler(node: DashboardNode):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def _send_json(self, obj: dict[str, Any], code: int = 200) -> None:
            raw = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            if self.path == "/":
                raw = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            elif self.path == "/api/status":
                with node.lock:
                    ox, oy, oyaw = node.odom_pose
                    vx, wz = node.vx, node.wz
                mx, my, myaw, src, _ = node.get_map_pose()
                self._send_json(
                    {
                        "odom_x": ox,
                        "odom_y": oy,
                        "odom_yaw_deg": math.degrees(oyaw),
                        "map_x": mx,
                        "map_y": my,
                        "map_yaw_deg": math.degrees(myaw),
                        "map_src": src,
                        "nav_state": node.nav_state,
                        "vx": vx,
                        "wz": wz,
                    }
                )
            else:
                self.send_error(404)

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8")) if length > 0 else {}
            if self.path == "/api/cmd":
                node.set_cmd(float(body.get("vx", 0.0)), float(body.get("wz", 0.0)))
                self._send_json({"ok": True})
            elif self.path == "/api/goto":
                name = str(body.get("name", "home")).strip()
                threading.Thread(target=node.run_hybrid_b2_goto, args=(name,), daemon=True).start()
                self._send_json({"ok": True, "msg": f"Đang chạy tới {name}..."})
            elif self.path == "/api/cancel":
                node.cancel_all()
                self._send_json({"ok": True})
            elif self.path == "/api/save_map":
                name = "".join(c for c in str(body.get("name", "lab_square_map")) if c.isalnum() or c in "_-")
                out_prefix = MAP_DIR / name
                cmd = f"source /opt/ros/jazzy/setup.bash && ros2 run nav2_map_server map_saver_cli -f {out_prefix}"
                res = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True, timeout=20)
                if res.returncode == 0 and (MAP_DIR / f"{name}.pgm").exists():
                    sha = hashlib.sha256((MAP_DIR / f"{name}.pgm").read_bytes()).hexdigest()
                    self._send_json({"ok": True, "msg": f"{out_prefix}.yaml (sha256={sha[:12]}...)"})
                else:
                    self._send_json({"ok": False, "msg": res.stderr or res.stdout})
            elif self.path == "/api/save_wp":
                wp_name = str(body.get("name", "")).strip().lower()
                if not wp_name:
                    self._send_json({"ok": False, "msg": "Tên điểm trống"})
                    return
                mx, my, myaw, src, cov = node.get_map_pose()
                for wp_file in [MAP_DIR / "lab_square_waypoints.yaml", CFG_DIR / "lab_square_waypoints.yaml"]:
                    doc = yaml.safe_load(wp_file.read_text(encoding="utf-8")) if wp_file.exists() else {"schema_version": 2, "frame_id": "map", "waypoints": {}}
                    wps = doc.setdefault("waypoints", {})
                    entry = wps.setdefault(wp_name, {"name": f"Trạm {wp_name}"})
                    entry["pose"] = [round(mx, 4), round(my, 4), round(myaw, 4)]
                    entry["amcl_cov"] = cov
                    wp_file.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True), encoding="utf-8")
                self._send_json({"ok": True, "msg": f"({mx:.4f}, {my:.4f}, yaw={math.degrees(myaw):+.2f}°) [{src}]"})
            else:
                self.send_error(404)

    return Handler


def main() -> None:
    rclpy.init()
    node = DashboardNode()
    spin_thread = threading.Thread(target=rclpy.spin, args=(node,), daemon=True)
    spin_thread.start()
    server = ThreadingHTTPServer(("127.0.0.1", 8899), make_handler(node))
    print("[adam_teachpoint_dashboard] Listening on http://127.0.0.1:8899", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        node.set_cmd(0.0, 0.0)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
