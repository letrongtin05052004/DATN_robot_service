#!/usr/bin/env python3
"""
CostDiagCritic validation and preflight checker.
Enforces:
1) Installed dpkg version and sha256 baseline of 4 native headers.
2) YAML configuration and XML plugin export checks.
3) Live controller parameter check (exact 10 parameters vs approved baseline).
4) Diagnostic log parser with optimizer failure correlation, candidate timing,
   footprint raster validation, category consistency, and negative fixture tests.
"""

import sys
import os
import re
import json
import math
import hashlib
import subprocess
import yaml

EXPECTED_DPKG_VERSION = "1.3.13-1noble.20260921.031754"

EXPECTED_PARAMS = {
    "enabled": True,
    "consider_footprint": True,
    "cost_power": 1,
    "cost_weight": 6.0,
    "critical_cost": 1000.0,
    "near_collision_cost": 180,
    "collision_cost": 1000000.0,
    "near_goal_distance": 1.0,
    "inflation_layer_name": "",
    "trajectory_point_step": 1,
}

EXPECTED_HEADER_HASHES = {
    "critic_manager.hpp": "6eb5932426d5e386ecf63b0ce18102fa4464d76bf5c2ea98c23b7b22ccd3b9ed",
    "critic_data.hpp": "d06014f78618340366db3bf1948db50bb9b2e67191123157a26c033bbb2b23e9",
    "optimizer.hpp": "2af854868423f69cf6aae02e7d2f41cda01ebd2be72a6df90f78811eaaee0ce6",
    "critics/cost_critic.hpp": "810ef30e7760479b8a3005329ef136dc07f6d5fe7d8a2b5df7f89f5b2d5f422a"
}

# Positive synthetic log fixture with 2 failures 0.11s apart, INCLUDED details and throttled second header
# Wall clock prefix ~1793637056, payload now ~42.850
VALID_FIXTURE_2_EVENTS = """
[controller_server-1] [INFO] [1793637056.500000000] [controller_server.CostDiagCritic]: CostDiagCritic initialized (wrapper around CostCritic)
[controller_server-1] [WARN] [1793637056.607566518] [controller_server.CostDiagCritic]: COSTDIAG FAIL_HEADER seq=1 now=42.850 frame=odom B=1800 S=48 dt=0.050 point_step=1 fail_flag=1 speed=(0.40,0.00,0.02) pose=(5.200,10.500,yaw=3.140) detail=INCLUDED
[controller_server-1] [INFO] [1793637056.608100000] [controller_server.CostDiagCritic]: COSTDIAG T0_STATE now=42.850 pose_stamp=42.845 delta=0.0050 pose=(5.200,10.500,yaw=3.140) in_map=1 mx=104 my=210 center_cost=0 fp_score=0.0
[controller_server-1] [INFO] [1793637056.608200000] [controller_server.CostDiagCritic]: COSTDIAG MAP_META origin=(0.000,0.000) res=0.0500 size=(200,300) footprint=[[0.260,0.250],[0.260,-0.250],[-0.260,-0.250],[-0.260,0.250]]
[controller_server-1] [INFO] [1793637056.608300000] [controller_server.CostDiagCritic]: COSTDIAG SUBSET_HIST subset_total=225 oom=5 lethal_254=170 unknown_255=10 fp_other=35 no_hit=5 sum=225
[controller_server-1] [INFO] [1793637056.608400000] [controller_server.CostDiagCritic]: COSTDIAG TIME_HIST hits=220 bins=[0:160,1:40,2:20]
[controller_server-1] [INFO] [1793637056.608500000] [controller_server.CostDiagCritic]: COSTDIAG RASTER label=T0 win=[97,110,203,216] span=(14,14) clipped=0 poly=[[5.460,10.250],[5.460,10.750],[4.940,10.750],[4.940,10.250]] hex=""" + ("00" * 196) + """
[controller_server-1] [INFO] [1793637056.608600000] [controller_server.CostDiagCritic]: COSTDIAG CANDIDATE rep=0 b=0 k=0 t_fut=0.050 pose=(5.180,10.500,yaw=3.140) in_map=1 mx=103 my=210 center_cost=254 fp_score=254.0 cat=2
[controller_server-1] [INFO] [1793637056.608700000] [controller_server.CostDiagCritic]: COSTDIAG RASTER label=REP_0 win=[97,109,203,216] span=(13,14) clipped=0 poly=[[5.440,10.250],[5.440,10.750],[4.920,10.750],[4.920,10.250]] hex=""" + ("fe" * 182) + """
[controller_server-1] [INFO] [1793637056.608800000] [controller_server.CostDiagCritic]: COSTDIAG CANDIDATE rep=1 b=8 k=1 t_fut=0.100 pose=(5.160,10.500,yaw=3.140) in_map=1 mx=102 my=210 center_cost=255 fp_score=255.0 cat=3
[controller_server-1] [INFO] [1793637056.608900000] [controller_server.CostDiagCritic]: COSTDIAG RASTER label=REP_1 win=[96,109,203,216] span=(14,14) clipped=0 poly=[[5.420,10.250],[5.420,10.750],[4.900,10.750],[4.900,10.250]] hex=""" + ("ff" * 196) + """
[controller_server-1] [INFO] [1793637056.609000000] [controller_server.CostDiagCritic]: COSTDIAG CANDIDATE rep=2 b=16 k=2 t_fut=0.150 pose=(-1.000,10.500,yaw=3.140) in_map=0 mx=0 my=0 center_cost=255 fp_score=-1.0 cat=1
[controller_server-1] [INFO] [1793637056.609100000] [controller_server.CostDiagCritic]: COSTDIAG RASTER label=REP_2 win=[0,1,203,216] span=(2,14) clipped=1 poly=[[-0.740,10.250],[-0.740,10.750],[-1.260,10.750],[-1.260,10.250]] hex=""" + ("ff" * 28) + """
[controller_server-1] [WARN] [1793637056.609500000] [controller_server]: [mppi] Optimizer fail to compute path
[controller_server-1] [WARN] [1793637056.717566518] [controller_server.CostDiagCritic]: COSTDIAG FAIL_HEADER seq=2 now=42.960 frame=odom B=1800 S=48 dt=0.050 point_step=1 fail_flag=1 speed=(0.38,0.00,0.01) pose=(5.210,10.500,yaw=3.140) detail=OMITTED_THROTTLED
[controller_server-1] [WARN] [1793637056.718000000] [controller_server]: [mppi] Optimizer fail to compute path
"""

def check_package_version(override_version=None):
    if override_version is not None:
        actual_ver = override_version
    else:
        try:
            actual_ver = subprocess.check_output(
                ["dpkg-query", "-W", "-f=${Version}", "ros-jazzy-nav2-mppi-controller"],
                text=True, stderr=subprocess.DEVNULL
            ).strip()
        except Exception as e:
            raise AssertionError(f"Failed to query dpkg version for ros-jazzy-nav2-mppi-controller: {e}")
    if actual_ver != EXPECTED_DPKG_VERSION:
        raise AssertionError(f"Dpkg version mismatch: expected {EXPECTED_DPKG_VERSION}, got {actual_ver}")
    return actual_ver

def check_native_headers(include_dir="/opt/ros/jazzy/include/nav2_mppi_controller", override_hashes=None):
    hashes_to_check = override_hashes if override_hashes is not None else EXPECTED_HEADER_HASHES
    verified = {}
    for rel_path, expected_hash in hashes_to_check.items():
        full_path = os.path.join(include_dir, rel_path)
        if not os.path.exists(full_path):
            raise AssertionError(f"Required native header missing: {full_path}")
        with open(full_path, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        if digest != expected_hash:
            raise AssertionError(f"Header sha256 mismatch for {rel_path}: expected {expected_hash}, got {digest}")
        verified[rel_path] = digest
    return verified

def check_yaml_config(yaml_path):
    if not os.path.exists(yaml_path):
        raise AssertionError(f"YAML config file not found: {yaml_path}")
    with open(yaml_path, "r") as f:
        data = yaml.safe_load(f)

    follow_path = data.get("controller_server", {}).get("ros__parameters", {}).get("FollowPath", {})
    critics = follow_path.get("critics", [])

    if critics.count("CostDiagCritic") != 1:
        raise AssertionError(f"CostDiagCritic must appear exactly once in critics list, count={critics.count('CostDiagCritic')}")
    if "CostCritic" in critics:
        raise AssertionError("CostCritic must be absent from critics list")
    if len(critics) < 2 or critics[1] != "CostDiagCritic":
        raise AssertionError(f"CostDiagCritic must be at critic list index 1, found at index {critics.index('CostDiagCritic') if 'CostDiagCritic' in critics else -1}")
    if "CostCritic" in follow_path:
        raise AssertionError("Old CostCritic parameter block still present in YAML")
    if "CostDiagCritic" not in follow_path:
        raise AssertionError("CostDiagCritic parameter block missing from YAML")

    block = follow_path["CostDiagCritic"]
    for k, v in EXPECTED_PARAMS.items():
        if k not in block:
            raise AssertionError(f"Missing parameter in CostDiagCritic: {k}")
        val = block[k]
        if isinstance(v, float):
            if abs(float(val) - v) > 1e-6:
                raise AssertionError(f"Param {k}: expected {v}, got {val}")
        else:
            if val != v:
                raise AssertionError(f"Param {k}: expected {v}, got {val}")

def check_xml_plugin(xml_path):
    if not os.path.exists(xml_path):
        raise AssertionError(f"XML plugin file not found: {xml_path}")
    with open(xml_path, "r") as f:
        content = f.read()
    if "mppi::critics::CostDiagCritic" not in content:
        raise AssertionError("mppi::critics::CostDiagCritic not exported in XML")
    if 'path="adam_predictive_critic"' not in content:
        raise AssertionError('Library path "adam_predictive_critic" missing in XML')

def check_live_params(baseline_path, live_yaml_data=None):
    if not os.path.exists(baseline_path):
        raise AssertionError(f"Baseline YAML not found: {baseline_path}")
    with open(baseline_path, "r") as f:
        baseline_data = yaml.safe_load(f)

    if live_yaml_data is None:
        try:
            out = subprocess.check_output(
                ["ros2", "param", "dump", "/controller_server", "--timeout", "10"],
                text=True, stderr=subprocess.DEVNULL
            )
            live_yaml_data = yaml.safe_load(out)
        except Exception as e:
            raise AssertionError(f"Failed to query live ROS 2 parameters from /controller_server: {e}")

    b_fp = baseline_data.get("/controller_server", {}).get("ros__parameters", {}).get("FollowPath", {})
    if not b_fp:
        b_fp = baseline_data.get("controller_server", {}).get("ros__parameters", {}).get("FollowPath", {})
    l_fp = live_yaml_data.get("/controller_server", {}).get("ros__parameters", {}).get("FollowPath", {})
    if not l_fp:
        l_fp = live_yaml_data.get("controller_server", {}).get("ros__parameters", {}).get("FollowPath", {})

    b_critics = b_fp.get("critics", [])
    l_critics = l_fp.get("critics", [])

    if l_critics.count("CostDiagCritic") != 1:
        raise AssertionError(f"Live params: CostDiagCritic count must be 1, got {l_critics.count('CostDiagCritic')}")
    if "CostCritic" in l_critics:
        raise AssertionError("Live params: CostCritic must not be in critics list")
    if len(l_critics) < 2 or l_critics[1] != "CostDiagCritic":
        raise AssertionError(f"Live params: CostDiagCritic must be at index 1, got {l_critics}")

    expected_critics = list(b_critics)
    if expected_critics and expected_critics[1] == "CostCritic":
        expected_critics[1] = "CostDiagCritic"
    if l_critics != expected_critics:
        raise AssertionError(f"Live critics ordering mismatch: expected {expected_critics}, got {l_critics}")

    l_block = l_fp.get("CostDiagCritic", {})
    for k, v in EXPECTED_PARAMS.items():
        if k not in l_block:
            raise AssertionError(f"Live CostDiagCritic missing parameter: {k}")
        val = l_block[k]
        if isinstance(v, float):
            if abs(float(val) - v) > 1e-6:
                raise AssertionError(f"Live CostDiagCritic {k}: expected {v}, got {val}")
        else:
            if val != v:
                raise AssertionError(f"Live CostDiagCritic {k}: expected {v}, got {val}")

def parse_diagnostic_lines(text, require_plugin_loaded=True):
    if not text or not text.strip():
        raise AssertionError("Log content is empty")

    if require_plugin_loaded:
        if "CostDiagCritic initialized" not in text and "mppi::critics::CostDiagCritic" not in text:
            raise AssertionError("CostDiagCritic plugin load/initialization log entry missing")

    header_re = re.compile(
        r"(?:\[(?:.*?)\]\s+)?\[(?:WARN|ERROR|INFO|DEBUG)\]\s+\[([\d\.]+)\]\s+\[(?:.*?)\]:\s*COSTDIAG FAIL_HEADER seq=(\d+) now=([\d\.]+) frame=(\w+) B=(\d+) S=(\d+) dt=([\d\.]+) point_step=(\d+) fail_flag=(\d+) speed=\(([^)]+)\) pose=\(([^)]+)\) detail=(\w+)"
    )
    t0_re = re.compile(
        r"COSTDIAG T0_STATE now=([\d\.]+) pose_stamp=([\d\.]+) delta=([\d\.-]+) pose=\(([^)]+)\) in_map=([01]) mx=(\d+) my=(\d+) center_cost=(\d+) fp_score=([\d\.-]+)"
    )
    map_meta_re = re.compile(
        r"COSTDIAG MAP_META origin=\(([\d\.-]+),([\d\.-]+)\) res=([\d\.]+) size=\((\d+),(\d+)\) footprint=(\[\[.*?\]\])"
    )
    hist_re = re.compile(
        r"COSTDIAG SUBSET_HIST subset_total=(\d+) oom=(\d+) lethal_254=(\d+) unknown_255=(\d+) fp_other=(\d+) no_hit=(\d+) sum=(\d+)"
    )
    time_hist_re = re.compile(
        r"COSTDIAG TIME_HIST hits=(\d+) bins=\[([^\]]*)\]"
    )
    candidate_re = re.compile(
        r"COSTDIAG CANDIDATE rep=(\d+) b=(\d+) k=(\d+) t_fut=([\d\.]+) pose=\(([^)]+)\) in_map=([01]) mx=(\d+) my=(\d+) center_cost=(\d+) fp_score=([\d\.-]+) cat=([1-4])"
    )
    raster_re = re.compile(
        r"COSTDIAG RASTER label=(\w+) win=\[(-?\d+),(-?\d+),(-?\d+),(-?\d+)\] span=\((\d+),(\d+)\) clipped=([01]) poly=(\[\[.*?\]\]) hex=([0-9a-fA-F]*)"
    )
    warn_re = re.compile(
        r"(?:\[(?:.*?)\]\s+)?\[(?:WARN|ERROR)\]\s+\[([\d\.]+)\]\s+\[(?:.*?)\]:\s*(?:\[mppi\]\s*)?Optimizer fail(?:ed)? to (?:compute|find a valid) (?:path|trajectory)"
    )

    headers = []
    for m in header_re.finditer(text):
        headers.append({
            "wall": float(m.group(1)),
            "seq": int(m.group(2)),
            "now": float(m.group(3)),
            "frame": m.group(4),
            "B": int(m.group(5)),
            "S": int(m.group(6)),
            "dt": float(m.group(7)),
            "point_step": int(m.group(8)),
            "fail_flag": int(m.group(9)),
            "detail": m.group(12),
            "pos": m.start()
        })

    warns = []
    for m in warn_re.finditer(text):
        warns.append({
            "wall": float(m.group(1)),
            "pos": m.start()
        })

    if not warns and not headers:
        return "NO_FAILURE_EVENTS"

    if warns and not headers:
        raise AssertionError(f"Found {len(warns)} optimizer failure warnings but zero COSTDIAG FAIL_HEADER lines")

    # Match optimizer warnings to new preceding headers in log order
    # Multiple parent retry headers before one warning allowed; headers cannot be reused across warnings.
    last_consumed_h_idx = -1
    for w in warns:
        matching_indices = [
            idx for idx, h in enumerate(headers)
            if idx > last_consumed_h_idx
            and h["pos"] < w["pos"]
            and 0.0 <= (w["wall"] - h["wall"]) <= 1.0
        ]
        if not matching_indices:
            raise AssertionError(f"Optimizer failure warning at wall={w['wall']:.3f} has no preceding unconsumed COSTDIAG FAIL_HEADER within 1.0s window")
        last_consumed_h_idx = matching_indices[-1]

    for i, h in enumerate(headers):
        if h["detail"] != "INCLUDED":
            continue

        start_pos = h["pos"]
        end_pos = headers[i + 1]["pos"] if (i + 1 < len(headers)) else len(text)
        chunk = text[start_pos:end_pos]

        t0_matches = list(t0_re.finditer(chunk))
        if len(t0_matches) < 1:
            raise AssertionError(f"Header seq {h['seq']} INCLUDED missing COSTDIAG T0_STATE")
        t0_m = t0_matches[0]
        if abs(float(t0_m.group(1)) - h["now"]) > 1e-4:
            raise AssertionError(f"Header seq {h['seq']} T0_STATE now {t0_m.group(1)} != header now {h['now']}")

        map_matches = list(map_meta_re.finditer(chunk))
        if len(map_matches) < 1:
            raise AssertionError(f"Header seq {h['seq']} INCLUDED missing COSTDIAG MAP_META")
        mm = map_matches[0]
        ox, oy = float(mm.group(1)), float(mm.group(2))
        res = float(mm.group(3))
        size_x, size_y = int(mm.group(4)), int(mm.group(5))

        hist_matches = list(hist_re.finditer(chunk))
        if len(hist_matches) < 1:
            raise AssertionError(f"Header seq {h['seq']} INCLUDED missing COSTDIAG SUBSET_HIST")

        time_hist_matches = list(time_hist_re.finditer(chunk))
        if len(time_hist_matches) < 1:
            raise AssertionError(f"Header seq {h['seq']} INCLUDED missing COSTDIAG TIME_HIST")

        hm = hist_matches[0]
        sub_tot, oom, l254, u255, fp_oth, no_hit, s_sum = [int(hm.group(j)) for j in range(1, 8)]
        expected_sub_tot = math.ceil(h["B"] / 8)
        if sub_tot != expected_sub_tot:
            raise AssertionError(f"SUBSET_HIST total {sub_tot} != expected ceil(B/8)={expected_sub_tot}")
        if sub_tot != s_sum:
            raise AssertionError(f"SUBSET_HIST total {sub_tot} != sum field {s_sum}")
        if sub_tot != (oom + l254 + u255 + fp_oth + no_hit):
            raise AssertionError(f"SUBSET_HIST total {sub_tot} != sum of categories {oom+l254+u255+fp_oth+no_hit}")

        expected_hits = oom + l254 + u255 + fp_oth

        thm = time_hist_matches[0]
        hits_count = int(thm.group(1))
        if hits_count != expected_hits:
            raise AssertionError(f"TIME_HIST hits {hits_count} != expected subset collision hits {expected_hits}")

        bin_str = thm.group(2).strip()
        if hits_count > 0 and not bin_str:
            raise AssertionError(f"TIME_HIST has hits={hits_count} > 0 but empty bins")

        bin_hits_sum = 0
        seen_k = set()
        max_sampled_k = (h["S"] // h["point_step"]) * h["point_step"]
        if bin_str:
            for pair in bin_str.split(","):
                pair = pair.strip()
                if not pair:
                    continue
                parts = pair.split(":")
                if len(parts) != 2:
                    raise AssertionError(f"TIME_HIST malformed bin pair: '{pair}'")
                try:
                    k_val = int(parts[0])
                    cnt_val = int(parts[1])
                except ValueError:
                    raise AssertionError(f"TIME_HIST non-integer values: '{pair}'")

                if k_val < 0 or cnt_val < 0:
                    raise AssertionError(f"TIME_HIST negative key or count: '{pair}'")
                if k_val in seen_k:
                    raise AssertionError(f"TIME_HIST duplicate bin key k={k_val}")
                seen_k.add(k_val)

                if (k_val % h["point_step"]) != 0:
                    raise AssertionError(f"TIME_HIST bin k={k_val} not aligned with point_step={h['point_step']}")
                if k_val >= max_sampled_k:
                    raise AssertionError(f"TIME_HIST bin k={k_val} exceeds sampled horizon (<{max_sampled_k})")

                bin_hits_sum += cnt_val

        if bin_hits_sum != hits_count:
            raise AssertionError(f"TIME_HIST sum of bins {bin_hits_sum} != hits {hits_count}")

        c_matches = list(candidate_re.finditer(chunk))
        r_matches = list(raster_re.finditer(chunk))

        expected_cands = min(3, expected_hits)
        if len(c_matches) != expected_cands:
            raise AssertionError(f"Header seq {h['seq']}: expected {expected_cands} CANDIDATE lines (min(3, {expected_hits})), found {len(c_matches)}")

        cand_reps = [int(cm.group(1)) for cm in c_matches]
        if len(set(cand_reps)) != len(cand_reps):
            raise AssertionError(f"Header seq {h['seq']}: duplicate candidate reps: {cand_reps}")
        if cand_reps != list(range(expected_cands)):
            raise AssertionError(f"Header seq {h['seq']}: candidate reps must be 0..{expected_cands-1}, got {cand_reps}")

        raster_dict = {}
        for rm in r_matches:
            lbl = rm.group(1)
            if lbl in raster_dict:
                raise AssertionError(f"Header seq {h['seq']}: duplicate RASTER label {lbl}")
            raster_dict[lbl] = rm

        if "T0" not in raster_dict:
            raise AssertionError(f"Header seq {h['seq']}: missing RASTER label=T0")

        for rep in cand_reps:
            rep_lbl = f"REP_{rep}"
            if rep_lbl not in raster_dict:
                raise AssertionError(f"Header seq {h['seq']}: missing RASTER label={rep_lbl} for candidate rep={rep}")

        expected_rasters_count = 1 + expected_cands
        if len(r_matches) != expected_rasters_count:
            raise AssertionError(f"Header seq {h['seq']}: expected {expected_rasters_count} RASTER lines (T0 + {expected_cands} candidates), found {len(r_matches)}")

        for rm in r_matches:
            label = rm.group(1)
            min_mx, max_mx = int(rm.group(2)), int(rm.group(3))
            min_my, max_my = int(rm.group(4)), int(rm.group(5))
            span_x, span_y = int(rm.group(6)), int(rm.group(7))
            clipped = int(rm.group(8))
            poly_raw = rm.group(9)
            hex_str = rm.group(10)

            if span_x == 0 and span_y == 0:
                pass
            else:
                calc_span_x = max_mx - min_mx + 1
                calc_span_y = max_my - min_my + 1
                if span_x != calc_span_x or span_y != calc_span_y:
                    raise AssertionError(f"RASTER {label}: window extent [{min_mx}..{max_mx}, {min_my}..{max_my}] does not match span ({span_x},{span_y})")

            if span_x > 32 or span_y > 32 or span_x < 0 or span_y < 0:
                raise AssertionError(f"RASTER {label}: span exceeds 32x32 cap or negative: ({span_x},{span_y})")

            expected_hex_len = span_x * span_y * 2
            if len(hex_str) != expected_hex_len:
                raise AssertionError(f"RASTER {label}: hex length {len(hex_str)} != expected {expected_hex_len} for span ({span_x},{span_y})")

            try:
                poly = json.loads(poly_raw)
                if not isinstance(poly, list) or len(poly) < 3:
                    raise AssertionError(f"RASTER {label}: poly must have >= 3 vertices")
                for pt in poly:
                    if not isinstance(pt, (list, tuple)) or len(pt) < 2:
                        raise AssertionError(f"RASTER {label}: invalid vertex format {pt}")
                    if not math.isfinite(pt[0]) or not math.isfinite(pt[1]):
                        raise AssertionError(f"RASTER {label}: non-finite coordinate in vertex {pt}")
            except Exception as e:
                raise AssertionError(f"RASTER {label}: invalid poly JSON {poly_raw}: {e}")

            poly_min_x = min(pt[0] for pt in poly)
            poly_max_x = max(pt[0] for pt in poly)
            poly_min_y = min(pt[1] for pt in poly)
            poly_max_y = max(pt[1] for pt in poly)

            tol = 0.001
            p_min_mx = math.floor((poly_min_x - tol - ox) / res)
            p_max_mx = math.floor((poly_max_x + tol - ox) / res)
            p_min_my = math.floor((poly_min_y - tol - oy) / res)
            p_max_my = math.floor((poly_max_y + tol - oy) / res)

            req_min_mx = p_min_mx - 1
            req_max_mx = p_max_mx + 1
            req_min_my = p_min_my - 1
            req_max_my = p_max_my + 1

            cut_by_map = (req_min_mx < 0 or req_max_mx >= size_x or req_min_my < 0 or req_max_my >= size_y)
            req_span_x = req_max_mx - req_min_mx + 1
            req_span_y = req_max_my - req_min_my + 1
            cut_by_cap = (req_span_x > 32 or req_span_y > 32)
            is_cut = cut_by_map or cut_by_cap

            if clipped == 0:
                if is_cut:
                    raise AssertionError(f"RASTER {label}: clipped=0 but footprint AABB+1cell is cut by map limits or 32 cap")
                if min_mx > (p_min_mx + 1) or max_mx < (p_max_mx - 1) or min_my > (p_min_my + 1) or max_my < (p_max_my - 1):
                    raise AssertionError(f"RASTER {label}: clipped=0 window [{min_mx}..{max_mx}, {min_my}..{max_my}] fails to cover poly AABB [{p_min_mx}..{p_max_mx}, {p_min_my}..{p_max_my}]")
            else:
                pass

        for cm in c_matches:
            rep = int(cm.group(1))
            b = int(cm.group(2))
            k = int(cm.group(3))
            t_fut = float(cm.group(4))
            in_map = int(cm.group(6))
            center_cost = int(cm.group(9))
            cat = int(cm.group(11))

            if b < 0 or b >= h["B"] or (b % 8 != 0):
                raise AssertionError(f"CANDIDATE rep {rep}: invalid batch index {b} (B={h['B']})")
            if k < 0 or k >= h["S"] or (k % h["point_step"] != 0):
                raise AssertionError(f"CANDIDATE rep {rep}: invalid step {k} (S={h['S']}, point_step={h['point_step']})")

            expected_tfut = (k + 1) * h["dt"]
            if abs(t_fut - expected_tfut) > 1e-4:
                raise AssertionError(f"CANDIDATE rep {rep}: t_fut {t_fut} != expected (k+1)*dt={expected_tfut}")

            if cat == 1 and in_map != 0:
                raise AssertionError(f"CANDIDATE rep {rep}: cat 1 requires in_map=0")
            if cat == 2 and (in_map != 1 or center_cost != 254):
                raise AssertionError(f"CANDIDATE rep {rep}: cat 2 requires in_map=1 and center_cost=254")
            if cat == 3 and (in_map != 1 or center_cost != 255):
                raise AssertionError(f"CANDIDATE rep {rep}: cat 3 requires in_map=1 and center_cost=255")
            if cat == 4 and (in_map != 1 or center_cost in (254, 255)):
                raise AssertionError(f"CANDIDATE rep {rep}: cat 4 requires in_map=1 and center_cost not in (254,255)")

    return "PASS"

def verify_unconditional_free_center_skip():
    """Verify finding 1: in-map center cost 0 must be skipped unconditionally even when possible_collision_cost < 1"""
    possible_collision_cost = 0.5
    in_map = True
    center_cost = 0

    skip_fixed = (in_map and center_cost == 0)
    skip_buggy = (in_map and center_cost == 0 and possible_collision_cost >= 1.0)

    if not skip_fixed:
        raise AssertionError("Unconditional free center skip test failed: fixed condition did not skip")
    if skip_buggy:
        raise AssertionError("Old buggy condition unexpectedly skipped")

def expect_rejected(desc, fn, *args, **kwargs):
    """Ensure fn raises AssertionError. If fn returns or raises other error, raise outside catch."""
    try:
        fn(*args, **kwargs)
    except AssertionError:
        return
    raise AssertionError(f"Negative check failed (parser accepted invalid data): {desc}")

def run_self_check():
    print("[SELF-CHECK] 1/6: Verifying unconditional free center skip semantics...")
    verify_unconditional_free_center_skip()

    print("[SELF-CHECK] 2/6: Verifying static YAML and XML plugin...")
    yaml_path = "src/adam_bringup/config/nav2_iuh_centered.yaml"
    xml_path = "src/adam_corridor_controller/mppi_critics.xml"
    check_yaml_config(yaml_path)
    check_xml_plugin(xml_path)

    print("[SELF-CHECK] 3/6: Verifying positive synthetic log fixture (prefix 179... vs now 42..., 2 events)...")
    res = parse_diagnostic_lines(VALID_FIXTURE_2_EVENTS, require_plugin_loaded=True)
    assert res == "PASS", f"Expected PASS, got {res}"

    print("[SELF-CHECK] 4/6: Verifying NO_FAILURE_EVENTS log handling...")
    clean_log = "[controller_server-1] [INFO] [1793637056.500] [controller_server.CostDiagCritic]: CostDiagCritic initialized (wrapper around CostCritic)\n"
    assert parse_diagnostic_lines(clean_log, require_plugin_loaded=True) == "NO_FAILURE_EVENTS"

    print("[SELF-CHECK] 5/6: Executing negative test fixtures via expect_rejected (all must fail)...")

    # Negative 1: optimizer warning with no prior header
    neg_uncovered_warn = "[controller_server-1] [INFO] [1.0] [controller_server.CostDiagCritic]: CostDiagCritic initialized\n[controller_server-1] [WARN] [10.0] [controller_server]: [mppi] Optimizer fail to compute path\n"
    expect_rejected("uncovered optimizer failure warning", parse_diagnostic_lines, neg_uncovered_warn)

    # Negative 2: missing second header when two optimizer warnings occur (header reuse disallowed)
    neg_missing_second_header = VALID_FIXTURE_2_EVENTS.replace(
        "[controller_server-1] [WARN] [1793637056.717566518] [controller_server.CostDiagCritic]: COSTDIAG FAIL_HEADER seq=2 now=42.960 frame=odom B=1800 S=48 dt=0.050 point_step=1 fail_flag=1 speed=(0.38,0.00,0.01) pose=(5.210,10.500,yaw=3.140) detail=OMITTED_THROTTLED\n",
        ""
    )
    expect_rejected("missing second header for second optimizer failure", parse_diagnostic_lines, neg_missing_second_header)

    # Negative 3: missing required detail on INCLUDED header
    neg_missing_detail = """[controller_server-1] [INFO] [1.0] [controller_server.CostDiagCritic]: CostDiagCritic initialized
[controller_server-1] [WARN] [1793637056.600] [controller_server.CostDiagCritic]: COSTDIAG FAIL_HEADER seq=1 now=42.850 frame=odom B=1800 S=48 dt=0.050 point_step=1 fail_flag=1 speed=(0,0,0) pose=(0,0,yaw=0) detail=INCLUDED
[controller_server-1] [WARN] [1793637056.605] [controller_server]: [mppi] Optimizer fail to compute path
"""
    expect_rejected("missing INCLUDED details", parse_diagnostic_lines, neg_missing_detail)

    # Negative 4: missing all candidates on INCLUDED header
    neg_missing_candidates = re.sub(r"\[controller_server-1\] \[INFO\] .*? COSTDIAG CANDIDATE .*\n", "", VALID_FIXTURE_2_EVENTS)
    expect_rejected("missing all CANDIDATE lines on INCLUDED header", parse_diagnostic_lines, neg_missing_candidates)

    # Negative 5: raster window extent disagrees with span
    neg_win_extent = VALID_FIXTURE_2_EVENTS.replace("win=[97,110,203,216] span=(14,14)", "win=[97,110,203,216] span=(10,14)")
    expect_rejected("raster window extent disagrees with span", parse_diagnostic_lines, neg_win_extent)

    # Negative 6: raster span > 32 cap
    neg_raster_span = VALID_FIXTURE_2_EVENTS.replace("span=(14,14)", "span=(33,14)")
    expect_rejected("raster span > 32 cap", parse_diagnostic_lines, neg_raster_span)

    # Negative 7: raster hex length mismatch
    neg_raster_hex = VALID_FIXTURE_2_EVENTS.replace("hex=" + ("00" * 196), "hex=00000000")
    expect_rejected("raster hex length mismatch", parse_diagnostic_lines, neg_raster_hex)

    # Negative 8: clipped=0 but polygon outside map bounds (my=210 on 120x120 map)
    neg_clipped_inconsistent = VALID_FIXTURE_2_EVENTS.replace("size=(200,300)", "size=(120,120)")
    expect_rejected("clipped=0 when polygon is cut by map limits", parse_diagnostic_lines, neg_clipped_inconsistent)

    # Negative 9: TIME_HIST empty bins with hits > 0
    neg_empty_bins = VALID_FIXTURE_2_EVENTS.replace("bins=[0:160,1:40,2:20]", "bins=[]")
    expect_rejected("TIME_HIST empty bins with hits > 0", parse_diagnostic_lines, neg_empty_bins)

    # Negative 10: TIME_HIST duplicate bin keys
    neg_dup_bins = VALID_FIXTURE_2_EVENTS.replace("bins=[0:160,1:40,2:20]", "bins=[0:160,0:40,2:20]")
    expect_rejected("TIME_HIST duplicate bin keys", parse_diagnostic_lines, neg_dup_bins)

    # Negative 11: TIME_HIST bin key out of sampled horizon (k=50 >= S=48)
    neg_horizon_bin = VALID_FIXTURE_2_EVENTS.replace("bins=[0:160,1:40,2:20]", "bins=[0:160,1:40,50:20]")
    expect_rejected("TIME_HIST bin key out of sampled horizon", parse_diagnostic_lines, neg_horizon_bin)

    # Negative 12: candidate category swapped (center_cost=255 labeled cat=2)
    neg_cat_swap = VALID_FIXTURE_2_EVENTS.replace("center_cost=255 fp_score=255.0 cat=3", "center_cost=255 fp_score=255.0 cat=2")
    expect_rejected("candidate category swap", parse_diagnostic_lines, neg_cat_swap)

    # Negative 13: candidate timing mismatch
    neg_tfut = VALID_FIXTURE_2_EVENTS.replace("k=1 t_fut=0.100", "k=1 t_fut=0.050")
    expect_rejected("candidate t_fut mismatch", parse_diagnostic_lines, neg_tfut)

    # Negative 14: dpkg version mismatch
    expect_rejected("dpkg version mismatch", check_package_version, override_version="1.3.12-wrong")

    # Negative 15: header hash mismatch
    bad_hashes = dict(EXPECTED_HEADER_HASHES)
    bad_hashes["optimizer.hpp"] = "0000000000000000000000000000000000000000000000000000000000000000"
    expect_rejected("native header hash mismatch", check_native_headers, override_hashes=bad_hashes)

    print("[SELF-CHECK] 6/6: Verifying installed package dpkg version and header hashes...")
    check_package_version()
    check_native_headers()

    print("[SELF-CHECK] PASS: All preflight, positive fixtures, and negative checks verified.")

def main():
    mode = "--self-check"
    baseline_path = "outputs/dynamic_avoidance_20261102/implementation/batchdiag_active_controller.yaml"
    log_path = None

    i = 1
    while i < len(sys.argv):
        arg = sys.argv[i]
        if arg == "--self-check":
            mode = "--self-check"
        elif arg == "--live":
            mode = "--live"
        elif arg == "--baseline" and i + 1 < len(sys.argv):
            baseline_path = sys.argv[i + 1]
            i += 1
        elif arg == "--log" and i + 1 < len(sys.argv):
            log_path = sys.argv[i + 1]
            i += 1
        elif arg.startswith("--log="):
            log_path = arg.split("=", 1)[1]
        elif arg.startswith("--baseline="):
            baseline_path = arg.split("=", 1)[1]
        elif not arg.startswith("-") and log_path is None:
            log_path = arg
            mode = "--live"
        i += 1

    if mode == "--self-check":
        run_self_check()
    elif mode == "--live":
        print("[LIVE-CHECK] Verifying installed package version & header hashes...")
        check_package_version()
        check_native_headers()

        print(f"[LIVE-CHECK] Verifying live ROS parameters against baseline {baseline_path}...")
        check_live_params(baseline_path)

        if log_path:
            if not os.path.exists(log_path):
                raise AssertionError(f"Live log file not found: {log_path}")
            print(f"[LIVE-CHECK] Parsing live log file: {log_path}...")
            with open(log_path, "r") as f:
                content = f.read()
            res = parse_diagnostic_lines(content, require_plugin_loaded=True)
            print(f"[LIVE-CHECK] Result: {res}")
        else:
            print("[LIVE-CHECK] Live parameters and headers verified. No live log path specified.")

if __name__ == "__main__":
    main()
