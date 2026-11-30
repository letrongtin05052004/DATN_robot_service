#!/usr/bin/env python3
"""Web Dashboard for Arrow-Key Teleop, Map Saving, Teachpoint Recording & Hybrid-B2 Goal Dispatch."""

from __future__ import annotations

import hashlib
import io
import json
import math
import sqlite3
import subprocess
import threading
import time
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped, Twist
from nav2_msgs.action import NavigateToPose
from nav_msgs.msg import OccupancyGrid, Odometry
import rclpy
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import LaserScan
from std_msgs.msg import String
from std_srvs.srv import Trigger
import tf2_ros
import yaml

from icp_localizer import icp_match_scans, scan_to_base_points

MAP_DIR = Path("/home/tinle/DATN/robot_service/ROS2/maps")
CFG_DIR = Path("/home/tinle/DATN/robot_service/ROS2/src/adam_bringup/config")
SQLITE_DB = Path("/home/tinle/DATN/robot_service/AI ADAM/data/khoa_co_khi.db")
ACTIVE_MAP_ID = "floor_x3_map"
TZ_VN = timezone(timedelta(hours=7))


def _sqlite_list_rooms() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (room_options, saved_teachpoints) from khoa_co_khi.db."""
    options: list[dict[str, Any]] = [
        {"id": "home", "label": "home — Điểm xuất phát / Sạc"},
        {"id": "sanh_chinh", "label": "sanh_chinh — Sảnh chính tầng X3"},
        {"id": "thang_may", "label": "thang_may — Khu Thang máy"},
        {"id": "nha_ve_sinh", "label": "nha_ve_sinh — Khu Nhà vệ sinh"},
    ]
    saved: list[dict[str, Any]] = []
    if not SQLITE_DB.exists():
        return options, saved
    con = sqlite3.connect(str(SQLITE_DB))
    try:
        cur = con.cursor()
        for ma, ten in cur.execute(
            "SELECT ma_phong, ten_tieng_viet FROM phong_ban WHERE ma_phong LIKE 'X03%' ORDER BY ma_phong"
        ).fetchall():
            options.append({"id": str(ma), "label": f"{ma} — {ten}"})
        for row in cur.execute(
            "SELECT id, ma_phong, name, pose_x, pose_y, pose_yaw, updated_at, ref_scan_json FROM teachpoints WHERE map_id=? ORDER BY updated_at DESC",
            (ACTIVE_MAP_ID,),
        ).fetchall():
            saved.append(
                {
                    "id": row[0],
                    "ma_phong": row[1] or "",
                    "name": row[2],
                    "x": float(row[3]),
                    "y": float(row[4]),
                    "yaw": float(row[5]),
                    "yaw_deg": round(math.degrees(float(row[5])), 1),
                    "updated_at": row[6],
                    "has_scan": bool(row[7]),
                }
            )
    finally:
        con.close()
    return options, saved


def _sqlite_load_ref_scan(wp_id: str) -> np.ndarray | None:
    if not SQLITE_DB.exists():
        return None
    con = sqlite3.connect(str(SQLITE_DB))
    try:
        row = con.execute(
            "SELECT ref_scan_json FROM teachpoints WHERE id=? AND map_id=?",
            (wp_id, ACTIVE_MAP_ID),
        ).fetchone()
        if not row or not row[0]:
            return None
        pts = json.loads(row[0])
        if not isinstance(pts, list) or len(pts) < 15:
            return None
        return np.asarray(pts, dtype=np.float32)
    except Exception:
        return None
    finally:
        con.close()


def _sqlite_save_teachpoint(
    wp_id: str,
    x: float,
    y: float,
    yaw: float,
    cov: list[float],
    ref_scan_pts: np.ndarray | None = None,
) -> str:
    """Save teachpoint (+ optional LiDAR reference scan) into SQLite and return display name."""
    now_iso = datetime.now(TZ_VN).isoformat(timespec="seconds")
    cov_str = json.dumps(cov)
    ref_scan_json = None
    if ref_scan_pts is not None and ref_scan_pts.shape[0] >= 15:
        ref_scan_json = json.dumps([[round(float(p[0]), 3), round(float(p[1]), 3)] for p in ref_scan_pts])
    disp_name = wp_id
    if not SQLITE_DB.exists():
        return disp_name
    con = sqlite3.connect(str(SQLITE_DB))
    try:
        cur = con.cursor()
        # Match phong_ban case-insensitively (e.g. x03.07 or X03.07)
        row = cur.execute(
            "SELECT ma_phong, ten_tieng_viet FROM phong_ban WHERE UPPER(ma_phong) = UPPER(?)",
            (wp_id,),
        ).fetchone()
        ma_phong = row[0] if row else None
        if row:
            disp_name = f"{row[0]} ({row[1]})"
            cur.execute(
                """UPDATE phong_ban
                   SET map_id=?, pose_x=?, pose_y=?, pose_yaw=?, amcl_cov=?, pose_updated_at=?
                   WHERE ma_phong=?""",
                (ACTIVE_MAP_ID, round(x, 4), round(y, 4), round(yaw, 4), cov_str, now_iso, ma_phong),
            )
        cur.execute(
            """INSERT INTO teachpoints (id, ma_phong, name, map_id, pose_x, pose_y, pose_yaw, amcl_cov, updated_at, ref_scan_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(id) DO UPDATE SET
                 ma_phong=excluded.ma_phong,
                 name=excluded.name,
                 map_id=excluded.map_id,
                 pose_x=excluded.pose_x,
                 pose_y=excluded.pose_y,
                 pose_yaw=excluded.pose_yaw,
                 amcl_cov=excluded.amcl_cov,
                 updated_at=excluded.updated_at,
                 ref_scan_json=COALESCE(excluded.ref_scan_json, teachpoints.ref_scan_json)""",
            (wp_id, ma_phong, disp_name, ACTIVE_MAP_ID, round(x, 4), round(y, 4), round(yaw, 4), cov_str, now_iso, ref_scan_json),
        )
        con.commit()
    finally:
        con.close()
    return disp_name

HTML_PAGE = """<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>ADAM Control & SLAM Mobile Dashboard</title>
<style>
  body { font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0; margin: 0; padding: 12px; -webkit-user-select: none; user-select: none; }
  .wrap { max-width: 960px; margin: 0 auto; }
  h1 { font-size: 19px; margin: 4px 0 6px; color: #38bdf8; }
  .sub { color: #94a3b8; font-size: 12.5px; margin-bottom: 12px; }
  .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
  @media (max-width: 720px) { .grid { grid-template-columns: 1fr; } }
  .card { background: #1e293b; border: 1px solid #334155; border-radius: 12px; padding: 14px; }
  .map-box { background: #0f172a; border: 1px solid #334155; border-radius: 10px; overflow: hidden; text-align: center; margin-bottom: 12px; min-height: 220px; display: flex; align-items: center; justify-content: center; }
  .map-box img { max-width: 100%; max-height: 46vh; object-fit: contain; display: block; margin: 0 auto; }
  .dpad { display: grid; grid-template-columns: repeat(3, 82px); gap: 10px; justify-content: center; margin: 10px 0; touch-action: none; }
  .key { height: 74px; border-radius: 14px; border: 1px solid #475569; background: #0f172a; color: #f8fafc; font-size: 28px; font-weight: 700; cursor: pointer; user-select: none; touch-action: none; display: flex; align-items: center; justify-content: center; }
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
  <div class="card" style="margin-bottom:14px;">
    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
      <b>Bản đồ SLAM trực tiếp (như RViz2)</b>
      <span id="map_info" style="font-size:12px; color:#94a3b8;">Đang chờ /map...</span>
    </div>
    <div class="map-box"><img id="slam_map" alt="SLAM Map"></div>
  </div>
  <div class="grid">
    <div class="card">
      <h3>1. Điều khiển Cảm ứng / Phím Hướng</h3>
      <div class="dpad">
        <div></div>
        <div class="key" id="k-up" onmousedown="pressKey('up')" onmouseup="releaseAll()" onmouseleave="releaseAll()" ontouchstart="event.preventDefault();pressKey('up')" ontouchend="event.preventDefault();releaseAll()" ontouchcancel="releaseAll()">↑</div>
        <div></div>
        <div class="key" id="k-left" onmousedown="pressKey('left')" onmouseup="releaseAll()" onmouseleave="releaseAll()" ontouchstart="event.preventDefault();pressKey('left')" ontouchend="event.preventDefault();releaseAll()" ontouchcancel="releaseAll()">←</div>
        <div class="key stop" id="k-stop" onclick="stopNow()" ontouchstart="event.preventDefault();stopNow()">STOP</div>
        <div class="key" id="k-right" onmousedown="pressKey('right')" onmouseup="releaseAll()" onmouseleave="releaseAll()" ontouchstart="event.preventDefault();pressKey('right')" ontouchend="event.preventDefault();releaseAll()" ontouchcancel="releaseAll()">→</div>
        <div></div>
        <div class="key" id="k-down" onmousedown="pressKey('down')" onmouseup="releaseAll()" onmouseleave="releaseAll()" ontouchstart="event.preventDefault();pressKey('down')" ontouchend="event.preventDefault();releaseAll()" ontouchcancel="releaseAll()">↓</div>
        <div></div>
      </div>
      <div class="row">
        <label>Tốc độ thẳng: <b id="v_lbl">0.20</b> m/s</label>
        <input type="range" id="v_lin" min="0.15" max="0.50" step="0.05" value="0.20" oninput="v_lbl.textContent=Number(this.value).toFixed(2)">
      </div>
      <div class="row">
        <label>Tốc độ xoay: <b id="w_lbl">0.30</b> rad/s</label>
        <input type="range" id="v_ang" min="0.20" max="0.80" step="0.05" value="0.30" oninput="w_lbl.textContent=Number(this.value).toFixed(2)">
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
        <select id="wp_select" style="background:#0f172a;color:#f8fafc;border:1px solid #475569;border-radius:6px;padding:7px 10px;max-width:240px;" onchange="document.getElementById('wp_name').value=this.value"></select>
      </div>
      <div class="row">
        <input type="text" id="wp_name" value="home" placeholder="Mã phòng (vd X03.07)" style="width:155px;">
        <button class="btn green" onclick="saveWp()">Lưu vào SQLite</button>
      </div>
      <div id="saved_rooms" class="stat" style="margin-top:10px; max-height:170px; overflow-y:auto;">Đang tải danh sách phòng từ SQLite...</div>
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
setInterval(() => {
  const img = document.getElementById('slam_map');
  if (img) img.src = '/api/map.png?t=' + Date.now();
}, 800);
setInterval(async () => {
  try {
    const r = await fetch('/api/status');
    const d = await r.json();
    document.getElementById('state').innerHTML =
      `Odom: (${d.odom_x.toFixed(3)}, ${d.odom_y.toFixed(3)}) yaw=${d.odom_yaw_deg.toFixed(1)}°<br>` +
      `Map Pose: (${d.map_x.toFixed(3)}, ${d.map_y.toFixed(3)}) yaw=${d.map_yaw_deg.toFixed(1)}° [${d.map_src}]<br>` +
      `Nav: <b>${d.nav_state}</b> | Cmd: vx=${d.vx.toFixed(2)}, wz=${d.wz.toFixed(2)}`;
    const mi = document.getElementById('map_info');
    if (mi && d.map_size) mi.textContent = d.map_size;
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
async function loadRooms() {
  try {
    const r = await fetch('/api/rooms');
    const d = await r.json();
    const sel = document.getElementById('wp_select');
    if (sel && sel.options.length === 0) {
      for (const o of (d.options || [])) {
        const opt = document.createElement('option');
        opt.value = o.id;
        opt.textContent = o.label;
        sel.appendChild(opt);
      }
    }
    const box = document.getElementById('saved_rooms');
    if (box) {
      if (!d.saved || d.saved.length === 0) {
        box.innerHTML = '<span style="color:#94a3b8;">Chưa lưu phòng nào vào SQLite (floor_x3_map).</span>';
      } else {
        box.innerHTML = '<b>Đã lưu trong SQLite (' + d.saved.length + ' điểm):</b><br>' + d.saved.map(s =>
          `<div style="display:flex;justify-content:space-between;align-items:center;margin-top:4px;gap:6px;">` +
          `<span><b>${s.id}</b> ${s.has_scan ? '<span style="color:#34d399">[ICP✓]</span> ' : ''}(${s.x.toFixed(2)}, ${s.y.toFixed(2)}, ${s.yaw_deg}°)</span>` +
          `<button class="btn" style="padding:3px 8px;font-size:11px;" onclick="goWp('${s.id}')">GO</button></div>`
        ).join('');
      }
    }
  } catch (e) {}
}
loadRooms();
async function saveWp() {
  const name = document.getElementById('wp_name').value.trim();
  if (!name) return;
  const r = await fetch('/api/save_wp', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({name})});
  const d = await r.json();
  logMsg(d.ok ? ('Đã lưu SQLite + YAML [' + name + ']: ' + d.msg) : ('Lỗi: ' + d.msg));
  if (d.ok) loadRooms();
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
        self._map_raw: tuple[int, int, float, float, float, np.ndarray] | None = None
        self.map_size_str = ""
        self.last_scan_pts: np.ndarray | None = None
        self.last_scan_odom: tuple[float, float, float] = (0.0, 0.0, 0.0)
        self.last_scan_ts: float = 0.0
        self.laser_offset: tuple[float, float, float] = (0.165, 0.020, 0.0)
        self._laser_offset_resolved: bool = False
        self.icp_status: str = ""

        self.create_subscription(Odometry, "/odom", self._on_odom, 20)
        scan_qos = QoSProfile(depth=5, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.create_subscription(LaserScan, "/scan_filtered", self._on_scan, scan_qos)
        map_qos = QoSProfile(
            depth=1,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )
        self.create_subscription(OccupancyGrid, "/map", self._on_map, map_qos)
        amcl_qos = QoSProfile(
            depth=1,
            reliability=ReliabilityPolicy.RELIABLE,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
        )
        self.create_subscription(PoseWithCovarianceStamped, "/amcl_pose", self._on_amcl, amcl_qos)
        self.create_subscription(String, "/adam/final_status", self._on_final_status, 10)
        self.create_timer(0.05, self._publish_loop)

    def _on_scan(self, msg: LaserScan) -> None:
        if not self._laser_offset_resolved and msg.header.frame_id:
            try:
                tf_l = self.tf_buffer.lookup_transform("base_footprint", msg.header.frame_id, rclpy.time.Time())
                q = tf_l.transform.rotation
                lyaw = math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))
                self.laser_offset = (float(tf_l.transform.translation.x), float(tf_l.transform.translation.y), lyaw)
                self._laser_offset_resolved = True
            except Exception:
                pass
        pts = scan_to_base_points(
            msg.ranges,
            float(msg.angle_min),
            float(msg.angle_increment),
            laser_offset=self.laser_offset,
            min_range_m=0.25,
            max_range_m=10.0,
        )
        with self.lock:
            self.last_scan_pts = pts
            self.last_scan_odom = self.odom_pose
            self.last_scan_ts = time.monotonic()

    def _wait_stationary(self, hold_s: float = 0.35, timeout_s: float = 3.0) -> float:
        t_still: float | None = None
        t0 = time.monotonic()
        while (time.monotonic() - t0) < timeout_s and not self._nav_cancel_event.is_set():
            with self.lock:
                vx, wz = self.odom_vel
            if abs(vx) < 0.02 and abs(wz) < 0.02:
                if t_still is None:
                    t_still = time.monotonic()
                elif (time.monotonic() - t_still) >= hold_s:
                    return time.monotonic()
            else:
                t_still = None
            time.sleep(0.03)
        return time.monotonic()

    def _capture_consistent_icp(
        self, ref_pts: np.ndarray, after_ts: float
    ) -> tuple[dict[str, Any], tuple[float, float, float]]:
        """P1-2 & P1-3: Capture 2 consecutive fresh stationary scans after `after_ts` and verify <4cm agreement."""
        results: list[tuple[dict[str, Any], tuple[float, float, float]]] = []
        last_ts = after_ts
        deadline = time.monotonic() + 2.5
        while len(results) < 2 and time.monotonic() < deadline and not self._nav_cancel_event.is_set():
            with self.lock:
                ts = self.last_scan_ts
                pts = self.last_scan_pts.copy() if self.last_scan_pts is not None else None
                od = self.last_scan_odom
            if pts is not None and ts > last_ts and (time.monotonic() - ts) <= 0.35:
                last_ts = ts
                r = icp_match_scans(pts, ref_pts, max_shift_m=1.60, max_yaw_deg=20.0)
                if not r.get("ok"):
                    return r, od
                results.append((r, od))
            else:
                time.sleep(0.04)
        if len(results) < 2:
            return {"ok": False, "reason": "stale_scan"}, (0.0, 0.0, 0.0)
        r1, _ = results[0]
        r2, od2 = results[1]
        if math.hypot(r2["move_x"] - r1["move_x"], r2["move_y"] - r1["move_y"]) > 0.04:
            return {"ok": False, "reason": "inconsistent_scans"}, od2
        return r2, od2

    def _on_map(self, msg: OccupancyGrid) -> None:
        w, h = int(msg.info.width), int(msg.info.height)
        res = float(msg.info.resolution)
        ox = float(msg.info.origin.position.x)
        oy = float(msg.info.origin.position.y)
        arr = np.asarray(msg.data, dtype=np.int16).reshape((h, w))
        with self.lock:
            self._map_raw = (w, h, res, ox, oy, arr)
            self.map_size_str = f"{w}x{h} ({w*res:.1f}m × {h*res:.1f}m)"

    def render_map_png(self) -> bytes | None:
        with self.lock:
            mr = self._map_raw
        if mr is None:
            return None
        w, h, res, ox, oy, g = mr
        img = np.full((h, w), 185, dtype=np.uint8)
        img[g == 0] = 250
        img[g >= 50] = 15
        img = np.flipud(img)
        rgb = Image.fromarray(img, mode="L").convert("RGB")
        draw = ImageDraw.Draw(rgb)
        # Draw origin (0,0) blue cross
        px0 = int(round((0.0 - ox) / res))
        py0 = h - 1 - int(round((0.0 - oy) / res))
        if 0 <= px0 < w and 0 <= py0 < h:
            draw.line([(px0 - 5, py0), (px0 + 5, py0)], fill=(56, 189, 248), width=2)
            draw.line([(px0, py0 - 5), (px0, py0 + 5)], fill=(56, 189, 248), width=2)
        # Draw saved SQLite teachpoint pins in amber
        _, saved_pts = _sqlite_list_rooms()
        for sp in saved_pts:
            sx = int(round((sp["x"] - ox) / res))
            sy = h - 1 - int(round((sp["y"] - oy) / res))
            if 0 <= sx < w and 0 <= sy < h:
                draw.ellipse([(sx - 4, sy - 4), (sx + 4, sy + 4)], fill=(245, 158, 11), outline=(15, 23, 42))
                draw.text((sx + 6, sy - 6), sp["id"], fill=(217, 119, 6))
        # Draw robot pose (red dot + green heading arrow)
        mx, my, myaw, _, _ = self.get_map_pose()
        rx = int(round((mx - ox) / res))
        ry = h - 1 - int(round((my - oy) / res))
        if 0 <= rx < w and 0 <= ry < h:
            r = max(4, int(round(0.25 / res)))
            draw.ellipse([(rx - r, ry - r), (rx + r, ry + r)], fill=(239, 68, 68), outline=(255, 255, 255))
            hx = int(round(rx + math.cos(myaw) * (r * 2.2)))
            hy = int(round(ry - math.sin(myaw) * (r * 2.2)))
            draw.line([(rx, ry), (hx, hy)], fill=(34, 197, 94), width=3)
        buf = io.BytesIO()
        rgb.save(buf, format="PNG")
        return buf.getvalue()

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
        wp = None
        for wp_file in [MAP_DIR / "floor_x3_waypoints.yaml", CFG_DIR / "floor_x3_waypoints.yaml", CFG_DIR / "lab_square_waypoints.yaml"]:
            if wp_file.exists():
                doc = yaml.safe_load(wp_file.read_text(encoding="utf-8")) or {}
                wp = doc.get("waypoints", {}).get(wp_name)
                if wp:
                    break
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

        # Step 2: Settle and run Pi 5 FinalPoseController FIRST so robot aligns to taught heading `tyaw`
        # (ensures 216-deg LiDAR faces the exact same walls as ref_scan before running ICP!)
        self.nav_state = f"SETTLE->{wp_name}"
        self._wait_stationary(hold_s=0.35, timeout_s=3.0)
        if self._nav_cancel_event.is_set():
            return

        def _send_final_and_wait(frame_id: str, fx: float, fy: float, fyaw: float, label: str) -> bool:
            self.nav_state = label
            self.final_status_event.clear()
            self.last_final_status = None
            fgoal = PoseStamped()
            fgoal.header.frame_id = frame_id
            fgoal.header.stamp = self.get_clock().now().to_msg()
            fgoal.pose.position.x = fx
            fgoal.pose.position.y = fy
            fgoal.pose.orientation.z = math.sin(fyaw * 0.5)
            fgoal.pose.orientation.w = math.cos(fyaw * 0.5)
            self.pub_final.publish(fgoal)
            if not (self.final_status_event.wait(timeout=22.0) and self.last_final_status):
                self.nav_state = f"FINAL_TIMEOUT@{wp_name}"
                return False
            st = self.last_final_status
            if st.get("status") != "DONE":
                self.nav_state = f"FAIL@{wp_name}({st.get('reason', '?')})"
                return False
            return True

        if not _send_final_and_wait("map", tx, ty, tyaw, f"FINAL_PI5->{wp_name}"):
            return

        t_settled = self._wait_stationary(hold_s=0.35, timeout_s=3.0)
        if self._nav_cancel_event.is_set():
            return

        # Step 3: Now that robot is aligned to `tyaw`, run 2D Point-to-Line ICP against ref_scan in pure `odom` frame!
        ref_pts = _sqlite_load_ref_scan(wp_name)
        if ref_pts is not None:
            icp, od_scan = self._capture_consistent_icp(ref_pts, t_settled)
            if icp.get("ok"):
                mv_x, mv_y, mv_yaw = float(icp["move_x"]), float(icp["move_y"]), float(icp["move_yaw"])
                shift_m = math.hypot(mv_x, mv_y)
                if shift_m > 0.45:
                    mx, my, myaw, _, _ = self.get_map_pose()
                    cm, sm = math.cos(myaw), math.sin(myaw)
                    hop_x = mx + cm * mv_x - sm * mv_y
                    hop_y = my + sm * mv_x + cm * mv_y
                    hop_yaw = math.atan2(math.sin(myaw + mv_yaw), math.cos(myaw + mv_yaw))
                    self.nav_state = f"ICP_HOP->{wp_name}({shift_m*100:.0f}cm)"
                    hop = NavigateToPose.Goal()
                    hop.pose.header.frame_id = "map"
                    hop.pose.header.stamp = self.get_clock().now().to_msg()
                    hop.pose.pose.position.x = hop_x
                    hop.pose.pose.position.y = hop_y
                    hop.pose.pose.orientation.z = math.sin(hop_yaw * 0.5)
                    hop.pose.pose.orientation.w = math.cos(hop_yaw * 0.5)
                    sf2 = self.nav_cli.send_goal_async(hop)
                    while not sf2.done() and not self._nav_cancel_event.is_set():
                        time.sleep(0.05)
                    if self._nav_cancel_event.is_set():
                        return
                    gh2 = sf2.result()
                    if gh2 and gh2.accepted:
                        self._active_goal_handle = gh2
                        rf2 = gh2.get_result_async()
                        while not rf2.done() and not self._nav_cancel_event.is_set():
                            time.sleep(0.05)
                        self._active_goal_handle = None
                        if self._nav_cancel_event.is_set():
                            return
                    if not _send_final_and_wait("map", hop_x, hop_y, hop_yaw, f"ICP_ALIGN->{wp_name}"):
                        return
                    t_settled = self._wait_stationary(hold_s=0.35, timeout_s=3.0)
                    icp, od_scan = self._capture_consistent_icp(ref_pts, t_settled)

                if icp.get("ok"):
                    mv_x, mv_y, mv_yaw = float(icp["move_x"]), float(icp["move_y"]), float(icp["move_yaw"])
                    shift_m = math.hypot(mv_x, mv_y)
                    self.icp_status = (
                        f"ICP OK ({shift_m*100:.1f}cm, {math.degrees(mv_yaw):+.1f}°, "
                        f"inlier={icp['inlier_ratio']}, rms={icp['rms_m']*100:.1f}cm, eig={icp['min_trans_eig']})"
                    )
                    print(f"[ICP] {wp_name}: {self.icp_status}", flush=True)
                    if 0.03 <= shift_m <= 0.48 or abs(math.degrees(mv_yaw)) >= 2.0:
                        ox, oy, oyaw = od_scan
                        co, so = math.cos(oyaw), math.sin(oyaw)
                        fx_o = ox + co * mv_x - so * mv_y
                        fy_o = oy + so * mv_x + co * mv_y
                        fyaw_o = math.atan2(math.sin(oyaw + mv_yaw), math.cos(oyaw + mv_yaw))
                        if not _send_final_and_wait("odom", fx_o, fy_o, fyaw_o, f"ICP_LOCK->{wp_name}"):
                            return
                        t_after = self._wait_stationary(hold_s=0.30, timeout_s=2.0)
                        ver, _ = self._capture_consistent_icp(ref_pts, t_after)
                        if ver.get("ok"):
                            rem_cm = math.hypot(ver["move_x"], ver["move_y"]) * 100.0
                            rem_deg = math.degrees(ver["move_yaw"])
                            self.nav_state = f"DONE@{wp_name}[ICP](err={rem_cm:.1f}cm, yaw={rem_deg:+.1f}°)"
                            return
                    self.nav_state = f"DONE@{wp_name}[ICP](err={shift_m*100:.1f}cm, yaw={math.degrees(mv_yaw):+.1f}°)"
                    return
            else:
                self.icp_status = f"ICP SKIP ({icp.get('reason')})"
                print(f"[ICP] {wp_name}: {self.icp_status}", flush=True)

        # Fallback: standard AMCL post-settle refine check (same as Lab)
        mx, my, myaw, _, _ = self.get_map_pose()
        dist_m = math.hypot(mx - tx, my - ty)
        dyaw_deg = math.degrees(math.atan2(math.sin(myaw - tyaw), math.cos(myaw - tyaw)))
        if 0.025 < dist_m < 0.25 or abs(dyaw_deg) > 1.5:
            if not _send_final_and_wait("map", tx, ty, tyaw, f"REFINE_PI5->{wp_name}"):
                return
            time.sleep(0.40)
            mx, my, myaw, _, _ = self.get_map_pose()
            dist_m = math.hypot(mx - tx, my - ty)
            dyaw_deg = math.degrees(math.atan2(math.sin(myaw - tyaw), math.cos(myaw - tyaw)))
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
            path = self.path.split("?", 1)[0]
            if path in ("/", "/index.html", ""):
                raw = HTML_PAGE.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            elif path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
            elif path == "/api/rooms":
                opts, saved = _sqlite_list_rooms()
                self._send_json({"options": opts, "saved": saved})
            elif path == "/api/map.png":
                png = node.render_map_png()
                if png is None:
                    self.send_error(503, "No /map yet")
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(png)))
                self.end_headers()
                self.wfile.write(png)
            elif self.path == "/api/status":
                with node.lock:
                    ox, oy, oyaw = node.odom_pose
                    vx, wz = node.vx, node.wz
                    msz = node.map_size_str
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
                        "map_size": msz,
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
                wp_name = str(body.get("name", "")).strip()
                if not wp_name:
                    self._send_json({"ok": False, "msg": "Tên điểm trống"})
                    return
                mx, my, myaw, src, cov = node.get_map_pose()
                with node.lock:
                    vx_now, wz_now = node.odom_vel
                    still_ok = abs(vx_now) < 0.02 and abs(wz_now) < 0.02
                    fresh_ok = node.last_scan_pts is not None and (time.monotonic() - node.last_scan_ts) <= 0.5
                    ref_pts = node.last_scan_pts.copy() if (still_ok and fresh_ok) else None
                disp_name = _sqlite_save_teachpoint(wp_name, mx, my, myaw, cov, ref_scan_pts=ref_pts)
                n_pts = int(ref_pts.shape[0]) if ref_pts is not None else 0
                for wp_file in [MAP_DIR / "floor_x3_waypoints.yaml", CFG_DIR / "floor_x3_waypoints.yaml"]:
                    doc = (
                        yaml.safe_load(wp_file.read_text(encoding="utf-8"))
                        if wp_file.exists()
                        else {"schema_version": 2, "map_id": ACTIVE_MAP_ID, "frame_id": "map", "waypoints": {}}
                    )
                    wps = doc.setdefault("waypoints", {})
                    entry = wps.setdefault(wp_name, {"name": disp_name})
                    entry["name"] = disp_name
                    entry["pose"] = [round(mx, 4), round(my, 4), round(myaw, 4)]
                    entry["amcl_cov"] = cov
                    wp_file.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True), encoding="utf-8")
                self._send_json({"ok": True, "msg": f"{disp_name} ({mx:.3f}, {my:.3f}, yaw={math.degrees(myaw):+.1f}°, scan={n_pts}pts) [{src}]"})
            else:
                self.send_error(404)

    return Handler


def main() -> None:
    rclpy.init()
    node = DashboardNode()
    spin_thread = threading.Thread(target=rclpy.spin, args=(node,), daemon=True)
    spin_thread.start()
    server = ThreadingHTTPServer(("0.0.0.0", 8899), make_handler(node))
    print("[adam_teachpoint_dashboard] Listening on http://0.0.0.0:8899", flush=True)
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
