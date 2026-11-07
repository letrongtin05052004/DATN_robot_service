"""Offline re-evaluation of Case 4 balcony metrics with block_start lateral threshold T (default locked 0.55).
Usage: python3 -I reeval_balcony.py <test_dynamic_navigation.py> <threshold> <nav_output/balcony dir>..."""
import sys, csv, json, types, math
src_path, thr, dirs = sys.argv[1], sys.argv[2], sys.argv[3:]
src = open(src_path).read()
import re
m = re.findall(r"abs\(lat_prox\)<=[0-9.]+", src)
assert len(m) == 1, "pattern"
src = src.replace(m[0], f"abs(lat_prox)<={float(thr)}")
mod = types.ModuleType("tdn"); mod.__file__ = src_path
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(src_path))); sys.argv = [src_path]
try:
    exec(compile(src, src_path, "exec"), mod.__dict__)
except SystemExit:
    pass
def conv(v):
    if v == "": return None
    if v in ("True", "False"): return v == "True"
    if v.startswith("["): return json.loads(v)
    try: return float(v)
    except ValueError: return v
for d in dirs:
    rows = [{k: conv(v) for k, v in r.items()} for r in csv.DictReader(open(f"{d}/trajectory.csv"))]
    plans = json.load(open(f"{d}/planned_paths.json")); states = json.load(open(f"{d}/collision_monitor_states.json")); guard = json.load(open(f"{d}/speed_guard_states.json"))
    rows = [r for r in rows if r["phase"] == "outbound"]; present = [r for r in rows if r.get("proxy_present") != 0]
    path = mod.initial_map_path(plans); events = mod.audit_events(states, guard)
    fp = [mod.path_frame_row(r, r.get("map_pose")) for r in present]
    if any(r is None for r in fp): print(d, "frame fail"); continue
    b = mod.balcony_yield_metrics(fp, path, events)
    ev = events + ([b["yield_interval"]] if b["pass"] and b.get("yield_interval") else [])
    sp = mod.speed_audit(fp, path, ev)
    crawl = [s for s in sp.get("samples", []) if "crawl" in s.get("reasons", [])]
    speed_pass = not any(f in ("overspeed", "crawl") for f in sp.get("failures", []))
    print(f"T={thr} {d.split('20261104/')[-1][:40]:40s} block_start={b['block_start_sim_s']} yield_pass={b['pass']} speed_pass={speed_pass} "
          f"crawl_n={len(crawl)} crawl_t={[round(s.get('sim_s', s.get('t', 0)), 2) for s in crawl][:6]}")
if __import__("os").environ.get("TRACE"):
    lo, hi = map(float, __import__("os").environ["TRACE"].split(","))
    for r in fp:
        if lo <= r["sim_s"] <= hi and int(r["sim_s"]*20) % 5 == 0:
            s_r, _ = mod._path_s(path, r["x"], r["y"]); s_p, lp = mod._path_s(path, r["proxy_x"], r["proxy_y"])
            print(f"  {r['sim_s']:.2f} v={r['speed_mps']:.3f} along={s_p-s_r:.2f} lat_prox={lp:+.3f} nav_v={r.get('nav_v')}")
