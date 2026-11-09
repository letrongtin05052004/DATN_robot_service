#!/usr/bin/env python3
"""
tools/ai_bench/generate_env_manifest.py

Tự động thu thập thông số môi trường phần cứng, runtime, mạng và LLM
cho bộ đo đạc Benchmark Trụ cột 2 (ADAM AI) theo tiêu chuẩn Giai đoạn 2.
Xuất file: outputs/ai_benchmark/manifests/env_manifest.json
"""

import os
import sys
import json
import socket
import datetime
import platform
import subprocess
from pathlib import Path

WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
OUTPUT_PATH = WORKSPACE_ROOT / "outputs" / "ai_benchmark" / "manifests" / "env_manifest.json"


def run_cmd(cmd: str) -> str:
    try:
        res = subprocess.run(
            cmd, shell=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10
        )
        return res.stdout.strip()
    except Exception as e:
        return f"ERROR: {e}"


def get_git_info() -> dict:
    return {
        "commit_hash": run_cmd("git rev-parse HEAD"),
        "branch": run_cmd("git rev-parse --abbrev-ref HEAD"),
        "is_dirty": bool(run_cmd("git status --porcelain")),
        "last_commit_msg": run_cmd("git log -1 --pretty=%B"),
        "last_commit_date": run_cmd("git log -1 --pretty=%cI"),
    }


def get_host_info() -> dict:
    cpu_model = run_cmd("lscpu | grep 'Model name' | cut -d: -f2").strip()
    cpu_cores = run_cmd("nproc")
    mem_total_kb = run_cmd("grep MemTotal /proc/meminfo | awk '{print $2}'")
    mem_total_gb = round(float(mem_total_kb) / (1024 * 1024), 2) if mem_total_kb.isdigit() else None

    # AC Power status
    ac_online = None
    for p in Path("/sys/class/power_supply").glob("A*"):
        online_file = p / "online"
        if online_file.exists():
            val = online_file.read_text().strip()
            if val in ("0", "1"):
                ac_online = (val == "1")
                break

    return {
        "hostname": socket.gethostname(),
        "os": platform.platform(),
        "kernel": platform.release(),
        "architecture": platform.machine(),
        "python_version": platform.python_version(),
        "cpu_model": cpu_model or platform.processor(),
        "cpu_cores": int(cpu_cores) if cpu_cores.isdigit() else None,
        "ram_total_gb": mem_total_gb,
        "ac_power_online": ac_online,
    }


def get_gpu_info() -> dict:
    gpu_csv = run_cmd("nvidia-smi --query-gpu=gpu_name,driver_version,memory.total --format=csv,noheader")
    if not gpu_csv or "ERROR" in gpu_csv:
        return {"has_nvidia_gpu": False, "raw": gpu_csv}

    parts = [p.strip() for p in gpu_csv.split(",")]
    name = parts[0] if len(parts) > 0 else "Unknown"
    driver = parts[1] if len(parts) > 1 else "Unknown"
    mem_total = parts[2] if len(parts) > 2 else "Unknown"

    cuda_ver = run_cmd("nvcc --version | grep release | awk '{print $5}' | tr -d ','")
    if not cuda_ver or "ERROR" in cuda_ver:
        cuda_ver = run_cmd("nvidia-smi | grep -i cuda | awk '{print $9}'")

    return {
        "has_nvidia_gpu": True,
        "gpu_name": name,
        "driver_version": driver,
        "cuda_version": cuda_ver or "Unknown",
        "memory_total": mem_total,
    }


def get_ollama_info() -> dict:
    ver = run_cmd("ollama --version")
    models_raw = run_cmd("ollama list")
    models = []
    for line in models_raw.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 4:
            models.append({
                "name": parts[0],
                "id": parts[1],
                "size": " ".join(parts[2:4]),
            })

    # Model specific details for qwen2.5:3b
    qwen_info = next((m for m in models if "qwen2.5:3b" in m["name"]), None)

    return {
        "version": ver,
        "models": models,
        "target_local_model": {
            "name": "qwen2.5:3b",
            "quantization": "Q4_K_M",
            "ollama_id": qwen_info["id"] if qwen_info else "unknown",
            "ollama_size": qwen_info["size"] if qwen_info else "unknown",
            "context_length": 2048,
        },
        "target_embedding_model": {
            "name": "mxbai-embed-large:latest",
            "dimensions": 1024,
        }
    }


def get_tailscale_info() -> dict:
    ts_status = run_cmd("tailscale status --json")
    ping_pi = run_cmd("tailscale ping -c 1 100.76.109.87 2>&1")
    
    is_direct = "via" in ping_pi and "derp" not in ping_pi.lower()
    
    latency_ms = None
    if "in " in ping_pi:
        try:
            latency_part = ping_pi.split("in ")[1].split()[0]
            if latency_part.endswith("ms"):
                latency_ms = float(latency_part[:-2])
            elif latency_part.endswith("s"):
                latency_ms = float(latency_part[:-1]) * 1000
        except Exception:
            pass

    return {
        "local_tailscale_ip": "100.102.71.122",
        "peer_pi5_ip": "100.76.109.87",
        "peer_tablet_ip": "100.113.168.78",
        "ping_output": ping_pi,
        "is_direct_lan_p2p": is_direct,
        "latency_ms": latency_ms,
    }


def collect_manifest() -> dict:
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    now_local = datetime.datetime.now()

    manifest = {
        "manifest_version": "1.0",
        "generated_at_utc": now_utc.isoformat(),
        "generated_at_local": now_local.isoformat(),
        "protocol_reference": "robot_service/ROS2/docs/acceptance/benchmark_protocol_v1.1.yaml",
        "git": get_git_info(),
        "host_compute": get_host_info(),
        "gpu": get_gpu_info(),
        "ollama": get_ollama_info(),
        "cloud_llm": {
            "provider": "DeepSeek Cloud",
            "model": "deepseek-flash",
            "base_url": os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
            "max_tokens": 220,
            "timeout_seconds": 20.0,
            "policy": "D7b_STRICT_LOCAL_FOR_IN_DB",
        },
        "audio_subsystem": {
            "stt_primary": "Google Web Speech API",
            "stt_fallback": "Azure Cognitive Speech Services",
            "tts_primary": "Microsoft Edge TTS (vi-VN-NamMinhNeural)",
            "tts_endpoint": "Raspberry Pi 5 Loa (MQTT stream)",
        },
        "network_mesh": get_tailscale_info(),
        "database": {
            "sqlite_path": "robot_service/AI ADAM/data/khoa_co_khi.db",
            "sqlite_exists": (WORKSPACE_ROOT / "robot_service/AI ADAM/data/khoa_co_khi.db").exists(),
            "chroma_dir": "robot_service/AI ADAM/vector_db/chroma_db",
            "chroma_exists": (WORKSPACE_ROOT / "robot_service/AI ADAM/vector_db/chroma_db").exists(),
        }
    }
    return manifest


def main():
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    manifest = collect_manifest()
    
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
        
    print(f"✅ Generated environment manifest successfully:")
    print(f"   -> {OUTPUT_PATH}")
    print(f"   - Git Commit: {manifest['git']['commit_hash'][:8]}")
    print(f"   - GPU: {manifest['gpu'].get('gpu_name')} (Driver {manifest['gpu'].get('driver_version')})")
    print(f"   - AC Power: {'ONLINE' if manifest['host_compute']['ac_power_online'] else 'BATTERY/OFFLINE'}")
    print(f"   - Pi 5 Tailscale Direct: {manifest['network_mesh']['is_direct_lan_p2p']} (Ping: {manifest['network_mesh']['latency_ms']} ms)")
    print(f"   - Local LLM: {manifest['ollama']['target_local_model']['name']} ({manifest['ollama']['target_local_model']['quantization']})")


if __name__ == "__main__":
    main()
