#!/usr/bin/env python3
"""Runner acoustic LA1 (S1/S2/S3) — wrapper mong quanh communication_live_runner.

Giong loa tong hop (gTTS) = SYNTHETIC, khong phai nguoi that -> khong ket luan PASS E2E.
Chi phat cau hoi qua loa Pi roi thu evidence san co; khong inject status/query,
khong tu mo process capture/observer (cha chay rieng).

CUA SO ACCEPT (--accept-timeout, mac dinh 90s): collect doi 'voice_query accepted:' theo
elapsed that (monotonic) thay vi ngat cung o buoc 19; het timeout thi trial van la
complete=false va KHONG duoc coi la PASS. Log backend va thu muc output truyen qua
--backend-log/--output-dir; asset cau hoi tai dung SOURCE_DIR cu.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNNER_PATH = ROOT / "artifacts" / "deploy_20261008" / "communication_live_runner.py"
HERE = ROOT / "artifacts" / "e2e_la1_acoustic_20261013_1210"
# Asset cau hoi da sinh o lan chay dau; giu rieng de --output-dir doi ma khong tao lai.
SOURCE_DIR = ROOT / "artifacts" / "e2e_la1_acoustic_20261013_1210"
ROUND = "acoustic"
REMOTE = "/tmp/adam_la1_acoustic_20261013_1210"
BACKEND_LOG = ROOT / "log" / "backend_stdout_la1_acoustic_20261013_1210.log"
VOICE_LOG = ROOT / "log" / "voice_listener.log"
PI = "pi5@192.168.1.121"
LABEL = "SYNTHETIC"
INPUT_VOLUME = 1.0
RUN_TIMEOUT = 120
MAX_SOURCE_SECONDS = 30.0
ACCEPT_TIMEOUT = 90.0
MAX_ACCEPT_TIMEOUT = 150.0
KNOWN_LIMITATION = ("collect doi accepted theo --accept-timeout (mac dinh 90s); het timeout van "
                    "ghi complete=false/0 ack_played nen khong duoc coi la PASS")

SSH_OPTS = ("-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "HostKeyAlias=robot-pi5",
            "-o", "UserKnownHostsFile=D:/robot_service/.ssh_known_hosts", "-o", "StrictHostKeyChecking=yes")

# Cau hoi tai hien scenario goc docs/test_E2E_la1.md; moi cau bat dau 'Adam oi,' (wake trong cung turn).
SCENES = {
    "S1": "Adam \u01a1i, em mu\u1ed1n so s\u00e1nh ng\u00e0nh C\u01a1 \u0111i\u1ec7n t\u1eed v\u1edbi ng\u00e0nh \u0110i\u1ec1u khi\u1ec3n v\u00e0 T\u1ef1 \u0111\u1ed9ng h\u00f3a. Hai ng\u00e0nh n\u00e0y h\u1ecdc nh\u1eefng ki\u1ebfn th\u1ee9c g\u00ec kh\u00e1c nhau v\u00e0 sau khi t\u1ed1t nghi\u1ec7p c\u00f3 th\u1ec3 l\u00e0m nh\u1eefng c\u00f4ng vi\u1ec7c n\u00e0o?",
    "S2": "Adam \u01a1i, em \u0111ang h\u1ecdc l\u1edbp m\u01b0\u1eddi hai, th\u00edch thi\u1ebft k\u1ebf h\u1ec7 th\u1ed1ng, tr\u00ed tu\u1ec7 nh\u00e2n t\u1ea1o v\u00e0 robot. Gi\u1eefa ba ng\u00e0nh C\u01a1 kh\u00ed, Ch\u1ebf t\u1ea1o m\u00e1y v\u00e0 C\u01a1 \u0111i\u1ec7n t\u1eed, em n\u00ean ch\u1ecdn ng\u00e0nh n\u00e0o ph\u00f9 h\u1ee3p nh\u1ea5t v\u1edbi s\u1edf th\u00edch c\u1ee7a m\u00ecnh, v\u00e0 v\u00ec sao?",
    "S3": "Adam \u01a1i, em l\u00e0 t\u00e2n sinh vi\u00ean, cho em h\u1ecfi V\u0103n ph\u00f2ng Gi\u00e1o v\u1ee5 Khoa C\u01a1 kh\u00ed \u1edf \u0111\u00e2u \u1ea1?",
}
# atempo 0.8 chi cho S2 (gTTS ~20s -> spoken ~25s, <30s tran capture).
ATEMPO = {"S2": 0.8}


def build_argv(args):
    """Chen SSH/SCP option pinned ngay sau ten lenh."""
    argv = list(args)
    if argv and argv[0] in ("ssh", "scp"):
        argv = [argv[0], *SSH_OPTS, *argv[1:]]
    return argv


def make_run():
    def run(*args):
        return subprocess.run(build_argv(args), stdin=subprocess.DEVNULL, check=True, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=RUN_TIMEOUT)
    return run


def probe_seconds(runner, remote_path, tag):
    """ffprobe thuc te tren Pi; fail neu thieu/khong huu han/vuot cap."""
    try:
        out = runner.run("ssh", runner.PI, "ffprobe -v error -show_entries format=duration "
                        f"-of default=nw=1:nk=1 '{remote_path}'").stdout.strip()
        value = float(out.splitlines()[-1])
    except Exception as exc:
        raise RuntimeError(f"[{LABEL}] ffprobe {tag} loi ({remote_path}): {exc}") from exc
    if not math.isfinite(value) or value <= 0:
        raise RuntimeError(f"[{LABEL}] {tag} duration khong hop le: {value!r} ({remote_path})")
    if value > MAX_SOURCE_SECONDS:
        raise RuntimeError(f"[{LABEL}] {tag} {value:.3f}s > cap {MAX_SOURCE_SECONDS:.0f}s; dung, khong cat.")
    return value


def make_play(runner, meta):
    def play(mp3):
        mp3 = Path(mp3)
        remote_mp3 = f"{REMOTE}/{mp3.name}"
        remote_wav = f"{REMOTE}/{mp3.stem}.wav"
        runner.run("scp", "-q", str(mp3), f"{runner.PI}:{remote_mp3}")
        src_dur = probe_seconds(runner, remote_mp3, "source")
        tempo = ATEMPO.get(meta["scene"])
        af = f"atempo={tempo},volume={INPUT_VOLUME}" if tempo else f"volume={INPUT_VOLUME}"
        runner.run("ssh", runner.PI,
                   f"ffmpeg -loglevel error -y -i '{remote_mp3}' -af {af} -ar 16000 -ac 1 '{remote_wav}'")
        spoken = probe_seconds(runner, remote_wav, "rendered")
        if meta["scene"] == "S2" and not 18.0 <= spoken <= 25.0:
            raise RuntimeError(f"[{LABEL}] rendered {spoken:.3f}s ngoai 18-25s cho S2; dung.")
        runner.run("ssh", runner.PI, f"aplay -q -D '{runner.SPEAKER}' '{remote_wav}'")
        meta.setdefault("playbacks", []).append({
            "clip": mp3.name, "source_duration_s": src_dur, "atempo": tempo, "filter": af,
            "input_volume": INPUT_VOLUME, "spoken_duration_s": spoken,
            "spoken_in_18_25": bool(spoken and 18.0 <= spoken <= 25.0),
            "label": LABEL, "synthetic": True})
        print(f"[{LABEL}] play {mp3.name} src={src_dur}s af={af} spoken={spoken}s", flush=True)
    return play


def make_adb_evidence(runner, sink):
    original = runner.collect_adb_evidence

    def collect_adb_evidence():
        info = {}
        try:
            info = {key: value for key, value in original().items()
                    if not key.startswith("logcat_full_")}
            adb = runner.get_adb_cmd()
            device_id = info.get("device_id")
            if sink.get("post_wait") and not (sink.get("dir") and adb and device_id):
                raise RuntimeError("post-wait ADB capture unavailable")
            if sink.get("dir") and adb and device_id:
                info.update(tablet_clock_offset_s=None, clock_uncertainty_s=None)
                try:
                    before = time.time()
                    tablet_epoch = float(runner.run(adb, "-s", device_id, "shell", "date", "+%s.%N").stdout.strip())
                    after = time.time()
                    if not all(math.isfinite(value) for value in (before, tablet_epoch, after)) or after < before:
                        raise ValueError("invalid clock sample")
                    info.update(tablet_clock_offset_s=tablet_epoch - (before + after) / 2,
                                clock_uncertainty_s=(after - before) / 2)
                except Exception as exc:
                    info["clock_error"] = str(exc)
                filename = "tablet_logcat_post_wait.txt" if sink.get("post_wait") else "tablet_logcat_full.txt"
                dest = Path(sink["dir"]) / filename
                proc = runner.run(adb, "-s", device_id, "logcat", "-d", "-v", "threadtime",
                                  "-s", "flutter:V", "RobotSocket:V", "*:S")
                dest.write_text(proc.stdout, encoding="utf-8", errors="replace")
                lines = proc.stdout.splitlines()
                info = {**info, "logcat_full_file": str(dest), "logcat_full_lines": len(lines),
                        "logcat_full_bytes": dest.stat().st_size}
        except Exception as exc:
            info = {key: value for key, value in info.items()
                    if not key.startswith("logcat_full_")}
            info["logcat_full_error"] = str(exc)
        return info

    return collect_adb_evidence


def _size(path):
    return path.stat().st_size if path.exists() else 0


def audit_trial(result, backend, journal, tablet, capture):
    """Derived evidence only; unknown timestamps/markers never imply PASS or lost caption."""
    lines = []
    try:
        offset = float(capture["tablet_clock_offset_s"])
        uncertainty = float(capture["clock_uncertainty_s"])
        if capture.get("clock_error") or not math.isfinite(offset) or not math.isfinite(uncertainty) or uncertainty < 0:
            raise ValueError("unknown clock")
        started = datetime.fromisoformat(result["started"])
        for line in tablet.splitlines():
            match = re.match(r"(\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d+)\s", line)
            if match:
                stamp = datetime.strptime(f"{started.year}-{match[1]}", "%Y-%m-%d %H:%M:%S.%f")
                # ponytail: trials <24h; year rollover ambiguous -> omit, never stale PASS.
                corrected = stamp.replace(tzinfo=started.tzinfo) - timedelta(seconds=offset)
                if started <= corrected - timedelta(seconds=uncertainty) and corrected < started + timedelta(days=1):
                    lines.append(line)
    except (KeyError, TypeError, ValueError, OverflowError):
        lines = []
    ids = list(dict.fromkeys(re.findall(r"\[msg_id=([\w-]+)\]", backend)
                            + list(result.get("message_ids") or [])))
    played = set(re.findall(r"Sent ACK status=played\s+message_id=([\w-]+)", journal))
    played.update(re.findall(r"Pi ACK: msg_id=([\w-]+) status=played", backend))
    segments = []
    for mid in ids:
        events = {kind: [] for kind in ("buffered", "progress", "completed")}
        for line in lines:
            match = re.search(r'Subtitle (buffered|progress|completed):\s+msg_id=([\w-]+)\s+text="(.*)"', line)
            if match and match[2] == mid:
                events[match[1]].append({"text": match[3], "source_line": line})
        expected = max((item["text"] for item in events["buffered"]), key=len, default=None)
        segments.append({"message_id": mid, "played": mid in played,
                         "completed": bool(events["completed"]),
                         "full_progress": (any(item["text"] == expected for item in events["progress"])
                                           if expected is not None else None),
                         "expected_text": expected, "events": events})
    return {"started": result.get("started"), "timestamp_policy": "threadtime minus measured tablet clock offset; uncertainty bound >= trial start, <24h; unknown clock/ambiguous rollover excluded",
            "capture": capture, "current_trial_lines": len(lines), "segments": segments,
            "reminder_activated_lines": [line for line in lines
                                         if "In-session listening reminder activated (#FF007F)" in line],
            "verdict": "COLLECT_ONLY", "label": LABEL}


def _read_from(path, offset):
    if not path.exists():
        return ""
    with path.open("rb") as stream:
        stream.seek(offset)
        return stream.read().decode("utf-8", errors="replace")


# Trich raw STT cua turn hien tai tu voice log (khong dung regex greedy cu cua runner).
STT_PATTERNS = (
    re.compile(r"STT result:\s*transcript=(?P<v>.+?)(?:\s+confidence=|\s*$)", re.I),
    re.compile(r"\[TURN EVIDENCE\].*?raw_stt='(?P<v>.*?)'\s+alternatives="),
    re.compile(r"\[STT REPAIR\].*?raw_stt='(?P<v>.*?)'\s+normalized_query="),
)


def extract_stt(raw_voice):
    """Tra ve (raw_stt, dong goc) — neo marker, non-greedy truoc alternatives/confidence."""
    for line in raw_voice.splitlines():
        for pattern in STT_PATTERNS:
            m = pattern.search(line)
            if m and m.group("v").strip():
                return m.group("v").strip(), line
    return "", ""


def reserve_run_dir(base):
    base.mkdir(parents=True, exist_ok=True)
    if not any(base.iterdir()):
        return base
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    candidate = base / f"run_{stamp}"
    n = 1
    while candidate.exists() and any(candidate.iterdir()):
        candidate = base / f"run_{stamp}_{n}"
        n += 1
    candidate.mkdir(parents=True, exist_ok=True)
    return candidate


def retain_logs(scene, run_dir, since):
    """Giu log S1 da phat tay (khong phat lai): voice tu moc HH:MM, backend nguyen file, journal theo --since."""
    trial_dir = run_dir / f"{scene}_retain"
    trial_dir.mkdir(parents=True, exist_ok=True)
    cut = f"{datetime.now():%Y-%m-%d} {since}"
    voice = VOICE_LOG.read_text(encoding="utf-8", errors="replace") if VOICE_LOG.exists() else ""
    kept = [ln for ln in voice.splitlines() if ln.startswith("[") and ln[1:17] >= cut]
    (trial_dir / "voice_raw.log").write_text("\n".join(kept) + "\n", encoding="utf-8")
    (trial_dir / "backend_raw.log").write_text(
        BACKEND_LOG.read_text(encoding="utf-8", errors="replace") if BACKEND_LOG.exists() else "", encoding="utf-8")
    try:
        journal = make_run()("ssh", PI,
                             f"journalctl -u audio-service --since '{since}' --no-pager -o short-iso").stdout
    except Exception as exc:
        journal = f"[SSH Error]: {exc}"
    (trial_dir / "journal_raw.log").write_text(journal, encoding="utf-8", errors="replace")
    print(f"[{LABEL}] retain {scene} since={since} -> {trial_dir} voice_lines={len(kept)}", flush=True)


def resolve_backend_log(value):
    """Bat buoc log backend ton tai TRUOC khi phat; mac dinh giu log cu."""
    path = Path(value).resolve() if value else BACKEND_LOG
    if not path.is_file():
        raise SystemExit(f"[{LABEL}] --backend-log khong ton tai hoac khong phai file: {path}")
    return path


def resolve_output_dir(value):
    """Output phai nam trong workspace; reserve_run_dir lo tao thu muc con moi (khong ghi de)."""
    base = Path(value).resolve() if value else HERE
    if base != ROOT and ROOT not in base.parents:
        raise SystemExit(f"[{LABEL}] --output-dir ngoai workspace: {base}")
    return base


def parse_accept_timeout(value):
    """Huu han trong (0, 150]; mac dinh 90s."""
    if value is None:
        return ACCEPT_TIMEOUT
    try:
        timeout = float(value)
    except (TypeError, ValueError):
        raise SystemExit(f"[{LABEL}] --accept-timeout khong phai so: {value!r}")
    if not math.isfinite(timeout) or timeout <= 0 or timeout > MAX_ACCEPT_TIMEOUT:
        raise SystemExit(f"[{LABEL}] --accept-timeout phai huu han trong (0, {MAX_ACCEPT_TIMEOUT:.0f}]: {value!r}")
    return timeout


def load_runner():
    spec = importlib.util.spec_from_file_location("communication_live_runner_la1", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def install(runner, scene, run_dir):
    runner.PI = PI
    runner.HERE = run_dir
    runner.ROUND = ROUND
    runner.REMOTE = REMOTE
    runner.BACKEND_LOG = BACKEND_LOG
    runner.run = make_run()
    pre = SOURCE_DIR / f"{scene}_source.mp3"  # tai dung asset cha da sinh (neu co), khong tao lai
    if pre.exists():
        runner.synthesize = lambda text, name, _p=pre: _p
    meta = {"scene": scene, "label": LABEL, "input_volume": INPUT_VOLUME, "atempo": ATEMPO.get(scene)}
    runner.play = make_play(runner, meta)
    sink = {"dir": None}
    runner.collect_adb_evidence = make_adb_evidence(runner, sink)
    return meta, sink


def collect_trial(runner, scene, prompt, run_dir, sink, meta, accept_timeout=ACCEPT_TIMEOUT):
    trial_dir = run_dir / scene
    trial_dir.mkdir(parents=True, exist_ok=True)
    sink["dir"] = trial_dir
    backend_offset = _size(runner.BACKEND_LOG)
    voice_offset = _size(runner.VOICE_LOG)
    journal_since = int(time.time()) - 1
    result = runner.collect(scene, scene, prompt, scene, accept_timeout=accept_timeout)
    (trial_dir / "original_result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    sink["post_wait"] = True
    capture = runner.collect_adb_evidence()
    sink.pop("post_wait", None)
    raw_backend = _read_from(runner.BACKEND_LOG, backend_offset)
    raw_voice = _read_from(runner.VOICE_LOG, voice_offset)
    try:
        raw_journal = runner.run("ssh", runner.PI,
                                 f"journalctl -u audio-service --since '@{journal_since}' --no-pager -o short-iso").stdout
    except Exception as exc:
        raw_journal = f"[SSH Error]: {exc}"
    (trial_dir / "backend_raw.log").write_text(raw_backend, encoding="utf-8", errors="replace")
    (trial_dir / "voice_raw.log").write_text(raw_voice, encoding="utf-8", errors="replace")
    (trial_dir / "journal_raw.log").write_text(raw_journal, encoding="utf-8", errors="replace")
    tablet_path = capture.get("logcat_full_file")
    if capture.get("logcat_full_error") or not tablet_path or Path(tablet_path).name != "tablet_logcat_post_wait.txt":
        tablet_path = None
    tablet = Path(tablet_path).read_text(encoding="utf-8", errors="replace") if tablet_path else ""
    result["derived_audit"] = audit_trial(result, raw_backend, raw_journal, tablet, capture)
    result["derived_audit"]["raw_sources"] = {"backend": str(trial_dir / "backend_raw.log"),
                                              "journal": str(trial_dir / "journal_raw.log"),
                                              "tablet": tablet_path}
    markers = [ln for ln in raw_voice.splitlines()
               if any(m in ln for m in ("[TURN EVIDENCE]", "[ANSWER EVIDENCE]", "[ROBOT ANSWER]",
                                        "Heard from MQTT Audio:", "voice_query accepted:"))]
    # Sua metadata dan xuat (khong doi raw log): gain = volume nguon phat, raw STT neo marker.
    stt_text, stt_line = extract_stt(raw_voice)
    if stt_text:
        result["raw_stt_legacy"] = result.get("raw_stt")
        result["raw_stt"] = stt_text
        result["raw_stt_provenance"] = stt_line
    result.update({
        "raw_offsets": {"backend": backend_offset, "voice": voice_offset, "journal_since": journal_since},
        "raw_stt_markers": markers,
        "raw_audio_metrics": {"available": False, "reason": "no_capture_process_policy"},
        "known_limitation": KNOWN_LIMITATION,
        "gain": INPUT_VOLUME,
        "accept_timeout_s": accept_timeout,
        "label": LABEL, "synthetic": True, "input_volume": INPUT_VOLUME, "atempo": meta["atempo"],
    })
    (trial_dir / "trial_result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[{LABEL}] {scene} stt={len(result.get('stt', []))} ack_played={len(result.get('ack_played', []))} "
          f"answer={bool(result.get('answer_text'))} markers={len(markers)}", flush=True)
    return result


def self_check():
    assert make_run()(sys.executable, "-c", "import sys; print(repr(sys.stdin.read()))").stdout.strip() == "''"
    ssh_argv = build_argv(["ssh", "-o", "BatchMode=yes", "pi5@192.168.1.121", "true"])
    scp_argv = build_argv(["scp", "-q", "a.mp3", "pi5@192.168.1.121:/tmp/x"])
    # Dang dong that cua voice_listener: raw_stt='...' alternatives=[...] confidence=...
    stt_line = ("[2026-10-13 12:19:20] \U0001f4cb [TURN EVIDENCE] session_id=s turn_id=t "
                "raw_stt='Adam \u01a1i, em \u0111ang h\u1ecdc l\u1edbp m\u01b0\u1eddi hai. V\u00e0 v\u00ec sao?' "
                "alternatives=[{'transcript': 'Adam \u01a1i, em \u0111ang h\u1ecdc l\u1edbp m\u01b0\u1eddi hai. V\u00e0 v\u00ec sao?', "
                "'confidence': 0.93022436}] confidence=0.93022436 normalized='em \u0111ang h\u1ecdc' "
                "reason='clean_transcript' needs_clarification=False")
    expect_stt = "Adam \u01a1i, em \u0111ang h\u1ecdc l\u1edbp m\u01b0\u1eddi hai. V\u00e0 v\u00ec sao?"
    assert (
        ssh_argv[: len(SSH_OPTS) + 1] == ["ssh", *SSH_OPTS]
        and scp_argv[: len(SSH_OPTS) + 1] == ["scp", *SSH_OPTS]
        and ssh_argv[-2:] == ["pi5@192.168.1.121", "true"]
        and LABEL == "SYNTHETIC" and INPUT_VOLUME == 1.0 and RUN_TIMEOUT == 120
        and ATEMPO == {"S2": 0.8} and ROUND == "acoustic"
        and REMOTE == "/tmp/adam_la1_acoustic_20261013_1210"
        and set(SCENES) == {"S1", "S2", "S3"}
        and all(v.startswith("Adam \u01a1i,") for v in SCENES.values())
        and SCENES["S1"].startswith("Adam \u01a1i, em mu\u1ed1n so s\u00e1nh ng\u00e0nh C\u01a1 \u0111i\u1ec7n t\u1eed")
        and all(t in SCENES["S2"] for t in ("C\u01a1 kh\u00ed", "Ch\u1ebf t\u1ea1o m\u00e1y", "C\u01a1 \u0111i\u1ec7n t\u1eed"))
        and SCENES["S2"].endswith("v\u00e0 v\u00ec sao?")
        and extract_stt(stt_line) == (expect_stt, stt_line)
    ), (ssh_argv, scp_argv)
    # CLI moi: asset cau hoi giu o SOURCE_DIR, output phai trong workspace, timeout huu han <=150.
    assert SOURCE_DIR == HERE == ROOT / "artifacts" / "e2e_la1_acoustic_20261013_1210"
    assert ACCEPT_TIMEOUT == 90.0 and MAX_ACCEPT_TIMEOUT == 150.0
    assert parse_accept_timeout(None) == 90.0 and parse_accept_timeout("30") == 30.0
    assert parse_accept_timeout(150.0) == 150.0
    assert resolve_output_dir(str(ROOT / "artifacts" / "e2e_la1_live_x")) == ROOT / "artifacts" / "e2e_la1_live_x"
    for bad in (0.0, -1.0, 150.5, float("inf"), float("nan"), "abc"):
        try:
            parse_accept_timeout(bad)
        except SystemExit:
            continue
        raise AssertionError(f"--accept-timeout {bad!r} phai bi tu choi")
    for bad_dir in (ROOT.parent, Path("C:/Windows")):
        try:
            resolve_output_dir(str(bad_dir))
        except SystemExit:
            continue
        raise AssertionError(f"--output-dir {bad_dir} ngoai workspace phai bi tu choi")
    try:
        resolve_backend_log(str(ROOT / "log" / "khong_ton_tai_xyz.log"))
    except SystemExit:
        pass
    else:
        raise AssertionError("--backend-log khong ton tai phai bi tu choi")
    print("self-check OK")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Acoustic LA1 S1/S2/S3 (SYNTHETIC, collect-only).")
    parser.add_argument("--scene", choices=("S1", "S2", "S3"))
    parser.add_argument("--self-check", action="store_true")
    parser.add_argument("--backend-log", help="log backend da ton tai; mac dinh giu log cu")
    parser.add_argument("--output-dir", help="thu muc output trong workspace; mac dinh HERE cu")
    parser.add_argument("--accept-timeout", type=float, default=None,
                        help="so giay cho 'voice_query accepted:', huu han <= 150 (mac dinh 90)")
    parser.add_argument("--retain", action="store_true", help="chi giu log da phat tay, khong phat lai")
    parser.add_argument("--since", default="12:17", help="moc HH:MM cho --retain (mac dinh 12:17, gom turn S1)")
    args = parser.parse_args(argv)
    if args.self_check:
        return self_check()
    if not args.scene:
        parser.error("--scene S1|S2|S3 la bat buoc khi phat that")
    global BACKEND_LOG
    BACKEND_LOG = resolve_backend_log(args.backend_log)
    output_dir = resolve_output_dir(args.output_dir)
    accept_timeout = parse_accept_timeout(args.accept_timeout)
    if args.retain:
        retain_logs(args.scene, reserve_run_dir(output_dir), args.since)
        return 0
    runner = load_runner()
    run_dir = reserve_run_dir(output_dir)
    meta, sink = install(runner, args.scene, run_dir)
    print(f"[{LABEL}] run_dir={run_dir} backend_log={BACKEND_LOG} remote={REMOTE}", flush=True)
    runner.run("ssh", runner.PI, f"mkdir -p '{REMOTE}'")
    result = collect_trial(runner, args.scene, SCENES[args.scene], run_dir, sink, meta, accept_timeout)
    summary = {
        "schema": "e2e_la1_acoustic_run/v1", "scene": args.scene, "label": LABEL, "synthetic": True,
        "input_volume": INPUT_VOLUME, "atempo": meta["atempo"], "remote": REMOTE, "pi": runner.PI,
        "run_dir": str(run_dir), "backend_log": str(BACKEND_LOG), "voice_log": str(runner.VOICE_LOG),
        "source_dir": str(SOURCE_DIR), "accept_timeout_s": accept_timeout,
        "ssh_opts": list(SSH_OPTS), "playbacks": meta.get("playbacks", []), "verdict": "COLLECT_ONLY",
        "known_limitation": KNOWN_LIMITATION,
        "note": "Giong loa tong hop (SYNTHETIC); khong phai nguoi that; khong ket luan PASS E2E.",
        "trial_complete": bool(result.get("complete")),
    }
    dest = run_dir / f"{args.scene}_summary.json"
    dest.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[{LABEL}] summary -> {dest}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
