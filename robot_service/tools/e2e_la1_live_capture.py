#!/usr/bin/env python3
"""Live E2E LA1 capture: robot/audio/input WAV + ack/output metadata.

Read-only observer, stdlib + paho-mqtt da cai. Khong mutate backend/status,
khong luu payload binary cua robot/audio/output va khong luu env/secret.
Giu nguyen payload WAV goc, ghi them metrics JSONL de lam bang chung.
"""
from __future__ import annotations

import argparse
import array
import io
import json
import math
import re
import sys
import threading
import time
import wave
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

DEFAULT_BROKER = "192.168.1.121"
DEFAULT_PORT = 1883
DEFAULT_SECONDS = 300
DEFAULT_OUTDIR = "artifacts/e2e_la1_live_20261013"
DEFAULT_STATUS_URL = "http://localhost:8008/status"

INPUT_TOPIC = "robot/audio/input"
ACK_TOPIC = "robot/audio/ack"
OUTPUT_TOPIC = "robot/audio/output"

REQUIRED_CHANNELS = 1
REQUIRED_RATE = 16000
REQUIRED_WIDTH = 2
CLIP_ABS = 32767
FULL_SCALE = 32768.0

# Ten key co the chua secret: gia tri se bi redact, chi giu ten key.
SECRET_HINT = re.compile(
    r"token|secret|passw|auth|credential|cookie|bearer|api[_-]?key|access[_-]?key",
    re.I,
)
# Whitelist key metadata an toan (khong chua binary/secret) duoc phep ghi gia tri.
SAFE_ID_KEYS = (
    "message_id", "session_id", "turn_id", "answer_id", "status", "type",
    "seq", "sample_rate", "format", "channels", "provider", "segment_index",
    "duration_ms", "error",
)


def _now_iso(epoch: float) -> str:
    return datetime.fromtimestamp(epoch, tz=timezone.utc).isoformat()


def analyze_wav(payload: bytes) -> dict:
    """Validate mono/16k/PCM16 + tinh duration/RMS/peak/clipping. Stdlib only."""
    info = {
        "bytes": len(payload), "valid_wav": False, "reason": "",
        "channels": None, "framerate": None, "sampwidth": None, "frames": None,
        "duration_s": None, "rms": None, "rms_dbfs": None,
        "peak": None, "peak_dbfs": None,
        "clipped_samples": None, "clipped_fraction": None, "clipping": None,
    }
    if not payload:
        info["reason"] = "empty_payload"
        return info
    try:
        with wave.open(io.BytesIO(payload), "rb") as wf:
            info["channels"] = wf.getnchannels()
            info["framerate"] = wf.getframerate()
            info["sampwidth"] = wf.getsampwidth()
            info["frames"] = wf.getnframes()
            comptype = wf.getcomptype()
            raw = wf.readframes(info["frames"]) if comptype == "NONE" else b""
    except (wave.Error, EOFError) as exc:
        info["reason"] = f"wav_error: {exc}"
        return info

    problems = []
    if info["channels"] != REQUIRED_CHANNELS:
        problems.append(f"channels={info['channels']}")
    if info["framerate"] != REQUIRED_RATE:
        problems.append(f"framerate={info['framerate']}")
    if info["sampwidth"] != REQUIRED_WIDTH:
        problems.append(f"sampwidth={info['sampwidth']}")
    if comptype != "NONE":
        problems.append(f"compression={comptype}")
    if problems:
        info["reason"] = "not_mono16k_pcm16: " + "; ".join(problems)
        return info

    expected = info["frames"] * info["channels"] * info["sampwidth"]
    if info["frames"] <= 0 or expected <= 0:
        info["reason"] = "empty_pcm"
        return info
    if len(raw) != expected:
        info["reason"] = f"truncated_pcm: expected {expected} got {len(raw)}"
        return info

    samples = array.array("h")
    samples.frombytes(raw[: (len(raw) // 2) * 2])
    if sys.byteorder == "big":
        samples.byteswap()
    n = len(samples)
    if n:
        peak = max(max(samples), -min(samples))
        sumsq = 0
        clipped = 0
        for s in samples:
            sumsq += s * s
            if s >= CLIP_ABS or s <= -CLIP_ABS:
                clipped += 1
        rms = math.sqrt(sumsq / n)
        info.update({
            "duration_s": round(info["frames"] / REQUIRED_RATE, 6),
            "rms": round(rms, 3),
            "rms_dbfs": round(20 * math.log10(rms / FULL_SCALE), 3) if rms > 0 else None,
            "peak": peak,
            "peak_dbfs": round(20 * math.log10(peak / FULL_SCALE), 3) if peak > 0 else None,
            "clipped_samples": clipped,
            "clipped_fraction": round(clipped / n, 6),
            "clipping": clipped > 0,
        })
    info["valid_wav"] = True
    info["reason"] = "ok"
    return info


MAX_STR = 200
# Field rut ra tu voice_query_envelope (KHONG ghi nguyen envelope).
ENVELOPE_SAFE_KEYS = ("session_id", "turn_id", "answer_id", "seq", "message_id")


def _safe_scalar(key, value):
    """Chi giu primitive; string bi cat ngan; key nghi secret -> redact."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        if key and SECRET_HINT.search(key):
            return "[redacted]"
        return value[:MAX_STR]
    return None  # dict/list/bytes -> bo qua, khong ghi nested


def safe_status_value(key, value):
    """Bien 1 gia tri status thanh primitive/whitelist an toan (bo dict/list la)."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k in ENVELOPE_SAFE_KEYS:
                scalar = _safe_scalar(k, v)
                if scalar is not None:
                    out[k] = scalar
        return out
    return _safe_scalar(key, value)


def json_metadata(payload: bytes) -> dict:
    """Metadata an toan cua payload JSON: chi key + whitelist, KHONG ghi raw/base64."""
    meta = {"is_json": False, "keys": [], "has_secret_keys": False, "fields": {}}
    stripped = payload.strip()
    if not stripped.startswith(b"{"):
        return meta
    try:
        obj = json.loads(stripped.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return meta
    if not isinstance(obj, dict):
        return meta
    meta["is_json"] = True
    meta["keys"] = sorted(k for k in obj if isinstance(k, str))
    meta["has_secret_keys"] = any(SECRET_HINT.search(k) for k in meta["keys"])
    fields = {}
    for k, v in obj.items():
        if k in SAFE_ID_KEYS:
            scalar = _safe_scalar(None, v)  # chi primitive; dict/list la bi bo
            if scalar is not None:
                fields[k] = scalar
    meta["fields"] = fields
    return meta


def resolve_run_dir(base: Path) -> Path:
    """Khong bao gio ghi de: base trong thi dung base, nguoc lai reserve subdir moi."""
    if not base.exists():
        base.mkdir(parents=True)
        return base
    if base.is_dir() and not any(base.iterdir()):
        return base
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    candidate = base / f"run_{stamp}"
    n = 1
    while candidate.exists() and candidate.is_dir() and any(candidate.iterdir()):
        candidate = base / f"run_{stamp}_{n}"
        n += 1
    candidate.mkdir(parents=True, exist_ok=True)
    return candidate


class Capture:
    """Giro file + counter; moi file mo bang mode 'x' de tuyet doi khong ghi de."""

    def __init__(self, run_dir: Path, capture_status: bool):
        self.run_dir = run_dir
        self.lock = threading.Lock()
        self.seq = 0
        self.counts = {"input": 0, "input_valid": 0, "input_invalid": 0,
                       "ack": 0, "output_meta": 0, "status_changes": 0}
        self.input_bytes = 0
        self.input_duration = 0.0
        self.first_input_ts = None
        self.last_input_ts = None
        self._metrics = (run_dir / "input_metrics.jsonl").open("x", encoding="utf-8")
        self._acks = (run_dir / "acks.jsonl").open("x", encoding="utf-8")
        self._output = (run_dir / "output_meta.jsonl").open("x", encoding="utf-8")
        self._status = (
            (run_dir / "status.jsonl").open("x", encoding="utf-8")
            if capture_status else None
        )

    def _write(self, handle, entry: dict):
        if handle is None:
            return
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        handle.flush()

    def capture_input(self, ts: float, payload: bytes, retained: bool):
        with self.lock:
            self.seq += 1
            seq = self.seq
        metrics = analyze_wav(payload)
        wav_path = self.run_dir / f"input_{seq:04d}.wav"
        with self.lock, open(wav_path, "xb") as fh:  # 'x': khong ghi de
            fh.write(payload)
        entry = {
            "seq": seq, "timestamp": _now_iso(ts), "epoch": ts,
            "topic": INPUT_TOPIC, "file": wav_path.name, "retained": retained,
            **metrics,
        }
        with self.lock:
            self.counts["input"] += 1
            self.counts["input_valid" if metrics["valid_wav"] else "input_invalid"] += 1
            self.input_bytes += metrics["bytes"]
            if metrics["duration_s"]:
                self.input_duration += metrics["duration_s"]
            self.first_input_ts = self.first_input_ts or ts
            self.last_input_ts = ts
            self._write(self._metrics, entry)
        tag = "valid" if metrics["valid_wav"] else metrics["reason"]
        print(f"[capture] {wav_path.name} {metrics['bytes']} bytes -> {tag}")

    def capture_ack(self, ts: float, payload: bytes):
        meta = json_metadata(payload)
        entry = {"timestamp": _now_iso(ts), "epoch": ts, "topic": ACK_TOPIC,
                 "bytes": len(payload), **meta}
        with self.lock:
            self.counts["ack"] += 1
            self._write(self._acks, entry)

    def capture_output_meta(self, ts: float, payload: bytes, retained: bool):
        meta = json_metadata(payload)
        media = "json_metadata" if meta["is_json"] else "binary_audio_redacted"
        entry = {"timestamp": _now_iso(ts), "epoch": ts, "topic": OUTPUT_TOPIC,
                 "bytes": len(payload), "retained": retained, "media": media, **meta}
        with self.lock:
            self.counts["output_meta"] += 1
            self._write(self._output, entry)

    def status_change(self, ts: float, changed: dict):
        if not changed:
            return
        safe = {}
        for key, entry in changed.items():
            frm = safe_status_value(key, entry.get("from"))
            to = safe_status_value(key, entry.get("to"))
            if frm == to:
                continue  # bot noise; ca 2 phia redact giong nhau cung bo
            safe[key] = {"from": frm, "to": to}
        if not safe:
            return
        with self.lock:
            self.counts["status_changes"] += 1
            self._write(self._status, {"timestamp": _now_iso(ts), "epoch": ts,
                                       "changed": safe})

    def close(self, summary: dict) -> Path:
        for handle in (self._metrics, self._acks, self._output, self._status):
            if handle is not None:
                handle.close()
        summary_path = self.run_dir / "summary.json"
        with open(summary_path, "x", encoding="utf-8") as fh:
            json.dump(summary, fh, ensure_ascii=False, indent=2)
        return summary_path


def _diff_status(prev, cur) -> dict:
    if not isinstance(cur, dict):
        return {}
    if prev is None:
        return {k: {"from": None, "to": cur[k]} for k in cur}
    out = {}
    for key in set(prev) | set(cur):
        if prev.get(key) != cur.get(key):
            out[key] = {"from": prev.get(key), "to": cur.get(key)}
    return out


def status_poller(url: str, interval: float, capture: Capture, stop: threading.Event):
    """Poll read-only /status; chi ghi khi co thay doi, khong mutate."""
    prev = None
    while not stop.is_set():
        try:
            with urlopen(url, timeout=3) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            capture.status_change(time.time(), _diff_status(prev, data))
            if isinstance(data, dict):
                prev = data
        except Exception:
            pass  # read-only: loi mang khong quan trong bang chung MQTT
        stop.wait(interval)


def run_capture(args) -> int:
    import paho.mqtt.client as mqtt
    try:
        from paho.mqtt.enums import CallbackAPIVersion
        client = mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2,
                             client_id=args.client_id)
    except Exception:
        client = mqtt.Client(client_id=args.client_id)

    run_dir = resolve_run_dir(Path(args.outdir))
    capture = Capture(run_dir, capture_status=not args.no_status)
    stop = threading.Event()
    started = time.time()

    def on_connect(_client, _userdata, _flags, rc, _properties=None):
        code = getattr(rc, "value", rc)
        print(f"[capture] connect rc={code}")
        for topic in (INPUT_TOPIC, ACK_TOPIC, OUTPUT_TOPIC):
            _client.subscribe(topic, qos=1)
            print(f"[capture] subscribed {topic}")

    def on_message(_client, _userdata, msg):
        payload = bytes(msg.payload) if isinstance(msg.payload, (bytes, bytearray)) else b""
        ts = time.time()
        if msg.topic == INPUT_TOPIC:
            capture.capture_input(ts, payload, bool(msg.retain))
        elif msg.topic == ACK_TOPIC:
            capture.capture_ack(ts, payload)
        elif msg.topic == OUTPUT_TOPIC:
            capture.capture_output_meta(ts, payload, bool(msg.retain))

    client.on_connect = on_connect
    client.on_message = on_message
    client.connect(args.broker, args.port, keepalive=30)
    client.loop_start()

    if not args.no_status:
        threading.Thread(target=status_poller,
                         args=(args.status_url, args.status_interval, capture, stop),
                         daemon=True).start()

    print(f"[capture] run_dir={run_dir} seconds={args.seconds} broker={args.broker}:{args.port}")
    deadline = time.monotonic() + args.seconds
    try:
        while time.monotonic() < deadline and not stop.is_set():
            time.sleep(0.2)
    except KeyboardInterrupt:
        print("[capture] interrupted")
    finally:
        stop.set()
        try:
            client.disconnect()
            client.loop_stop()
        except Exception:
            pass

    ended = time.time()
    summary = {
        "schema": "e2e_la1_live_capture/v1",
        "run_dir": str(run_dir.resolve()),
        "broker": f"{args.broker}:{args.port}",
        "topics": {"wav": INPUT_TOPIC, "ack": ACK_TOPIC,
                   "output_meta_only": OUTPUT_TOPIC},
        "status_url": None if args.no_status else args.status_url,
        "seconds_requested": args.seconds,
        "started": _now_iso(started), "ended": _now_iso(ended),
        "elapsed_s": round(ended - started, 3),
        "counts": capture.counts,
        "input_total_bytes": capture.input_bytes,
        "input_total_duration_s": round(capture.input_duration, 3),
        "first_input": _now_iso(capture.first_input_ts) if capture.first_input_ts else None,
        "last_input": _now_iso(capture.last_input_ts) if capture.last_input_ts else None,
        "output_payload_stored": False,
        "note": "Chi luu metadata output; KHONG luu binary/base64/secrets.",
    }
    summary_path = capture.close(summary)
    print(f"[capture] summary -> {summary_path}")
    return 0


def _make_wav(samples, rate: int = REQUIRED_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(array.array("h", samples).tobytes())
    return buf.getvalue()


def run_self_check() -> int:
    import tempfile

    samples = [0, 100, -100, 32767, -32768, 1000, -1000, 500]
    info = analyze_wav(_make_wav(samples))
    assert info["valid_wav"] is True, info
    assert info["channels"] == 1 and info["framerate"] == 16000 and info["sampwidth"] == 2
    assert info["frames"] == len(samples)
    assert abs(info["duration_s"] - len(samples) / 16000) < 1e-6
    assert info["peak"] == 32768 and info["clipped_samples"] == 2 and info["clipping"] is True
    expect_rms = math.sqrt(sum(s * s for s in samples) / len(samples))
    assert abs(info["rms"] - expect_rms) < 0.01, (info["rms"], expect_rms)

    bad = analyze_wav(_make_wav([1, 2, 3], rate=8000))
    assert bad["valid_wav"] is False and "not_mono16k_pcm16" in bad["reason"]
    assert analyze_wav(b"")["valid_wav"] is False
    assert analyze_wav(b"not a wav")["valid_wav"] is False

    meta = json_metadata(b'{"message_id": "seg_1", "api_key": "SHOULD_NOT_LEAK", "seq": 3}')
    assert meta["is_json"] and meta["has_secret_keys"] is True
    assert meta["fields"] == {"message_id": "seg_1", "seq": 3}
    assert "SHOULD_NOT_LEAK" not in json.dumps(meta)

    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp) / "artifacts/e2e_la1_live_20261013"
        first = resolve_run_dir(base)
        (first / "input_0001.wav").write_bytes(b"x")
        second = resolve_run_dir(base)
        assert second != first and second.parent == base, (first, second)

    # PCM khai bao nhung thieu byte, hoac rong, phai bi reject (khong coi la valid)
    full = _make_wav([10, -10, 20, -20, 30, -30])
    truncated = analyze_wav(full[:-4])
    assert truncated["valid_wav"] is False and "truncated_pcm" in truncated["reason"], truncated
    empty = analyze_wav(_make_wav([]))
    assert empty["valid_wav"] is False and empty["reason"] == "empty_pcm", empty

    # json fields chi primitive: dict long mang secret khong duoc ro ri
    nested = json_metadata(b'{"message_id":"m","error":{"token":"LEAK_ME"},"seq":7}')
    assert nested["fields"] == {"message_id": "m", "seq": 7}, nested
    assert "LEAK_ME" not in json.dumps(nested)

    # status change phai giu from/to that, KHONG duoc rong
    diff = _diff_status(
        {"thinking": False, "speaking": False},
        {"thinking": True, "speaking": False})
    assert diff == {"thinking": {"from": False, "to": True}}, diff
    env_safe = safe_status_value(
        "voice_query_envelope", {"turn_id": "t1", "api_key": "LEAK"})
    assert env_safe == {"turn_id": "t1"}, env_safe

    with tempfile.TemporaryDirectory() as tmp:
        run = Path(tmp) / "run"
        run.mkdir()
        cap = Capture(run, capture_status=True)
        cap.status_change(1000.0, diff)
        cap.status_change(1001.0, {"speaking": {"from": False, "to": False}})
        cap.close({"counts": cap.counts})
        lines = (run / "status.jsonl").read_text(encoding="utf-8").splitlines()
        records = [json.loads(line) for line in lines]
        assert len(records) == 1 and records[0]["changed"]["thinking"] == {"from": False, "to": True}, records

    # bien validation
    assert valid_seconds(300) and not valid_seconds(0) and not valid_seconds(float("inf")) and not valid_seconds(3601)
    assert valid_interval(1.0) and not valid_interval(0) and not valid_interval(float("nan"))
    assert valid_port(1883) and not valid_port(0) and not valid_port(70000)

    print("self-check OK")
    return 0


def _finite(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def valid_seconds(value) -> bool:
    """Huu han va trong (0, 3600] giay."""
    return _finite(value) and 0 < value <= 3600


def valid_interval(value) -> bool:
    """Huu han va > 0 giay."""
    return _finite(value) and value > 0


def valid_port(value) -> bool:
    """So nguyen trong 1..65535."""
    return isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 65535


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Live E2E LA1 MQTT capture (read-only, khong ket luan PASS).")
    parser.add_argument("--broker", default=DEFAULT_BROKER)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--seconds", type=float, default=DEFAULT_SECONDS,
                        help=f"thoi gian capture co chan (mac dinh {DEFAULT_SECONDS}s)")
    parser.add_argument("--outdir", default=DEFAULT_OUTDIR)
    parser.add_argument("--client-id", default="e2e_la1_live_capture")
    parser.add_argument("--status-url", default=DEFAULT_STATUS_URL)
    parser.add_argument("--status-interval", type=float, default=1.0)
    parser.add_argument("--no-status", action="store_true",
                        help="tat poll read-only localhost /status")
    parser.add_argument("--self-check", action="store_true",
                        help="chay assert metrics voi WAV in-memory roi thoat")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.self_check:
        return run_self_check()
    if not valid_port(args.port):
        raise SystemExit("--port phai la so nguyen trong 1..65535")
    if not valid_seconds(args.seconds):
        raise SystemExit("--seconds phai huu han va trong (0, 3600]")
    if not args.no_status and not valid_interval(args.status_interval):
        raise SystemExit("--status-interval phai huu han va > 0")
    return run_capture(args)


if __name__ == "__main__":
    raise SystemExit(main())
