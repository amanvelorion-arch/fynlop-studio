#!/usr/bin/env python3
import json
import getpass
import os
import re
import signal
import subprocess
import sys
import time
from collections import deque
import urllib.error
import urllib.request
from pathlib import Path

import psutil

BASE = Path("/home/ubuntu")
RVC = BASE / "Retrieval-based-Voice-Conversion-WebUI"
SERVICE_PREFIX = "fynlop-app@"
APPLICATIONS = {
    "comfyui": {
        "name": "ComfyUI", "port": 8188, "route": "/comfyui/",
        "minimum_free_vram_mib": 10000,
        "cwd": BASE / "ComfyUI", "python": BASE / "ComfyUI/venv/bin/python",
        "args": ["main.py", "--listen", "127.0.0.1", "--port", "8188"],
        "signature": "/home/ubuntu/ComfyUI/main.py",
    },
    "music": {
        "name": "ACE-Step Music", "port": 7860, "route": "/music/",
        "minimum_free_vram_mib": 10000,
        "cwd": BASE / "ACE-Step-1.5", "python": "/bin/bash",
        "args": ["/home/ubuntu/ACE-Step-1.5/start_gradio_ui.sh"],
        "environment": {"PORT": "7860", "SERVER_NAME": "127.0.0.1", "LANGUAGE": "en"},
        "signature": "/home/ubuntu/ACE-Step-1.5",
    },
    "voice": {
        "name": "RVC Voice", "port": 7865, "route": "/voice/",
        "minimum_free_vram_mib": 7000,
        "cwd": RVC, "python": RVC / ".venv/bin/python",
        "args": ["webui.py"],
        "environment": {"PYTHONPATH": "/home/ubuntu/Retrieval-based-Voice-Conversion-WebUI/tools"},
        "signature": "/home/ubuntu/Retrieval-based-Voice-Conversion-WebUI/webui.py",
    },
    "tts": {
        "name": "Fish Audio S2-Pro", "port": 7867, "route": "/tts/ui",
        "minimum_free_vram_mib": 22000,
        "cwd": BASE / "fish-speech", "python": BASE / "fish-speech/.venv/bin/python",
        "args": [
            "tools/api_server.py",
            "--listen", "127.0.0.1:7867",
            "--llama-checkpoint-path", "/home/ubuntu/models/audio/fish-speech/s2-pro",
            "--decoder-checkpoint-path", "/home/ubuntu/models/audio/fish-speech/s2-pro/codec.pth",
            "--device", "cuda:0",
            "--workers", "1",
        ],
        "signature": "/home/ubuntu/fish-speech/tools/api_server.py",
        "service_unit": "fish-audio-s2-pro.service",
        "health_path": "/v1/health",
        "startup_timeout_seconds": 900,
    },
    "separate": {
        "name": "UVR Vocal Separation", "port": 7868, "route": "/separate/",
        "minimum_free_vram_mib": 5000,
        "cwd": RVC, "python": RVC / ".venv/bin/python",
        "args": ["/home/ubuntu/uvr_app.py"],
        "environment": {
            "PYTHONPATH": (
                "/home/ubuntu/Retrieval-based-Voice-Conversion-WebUI/tools:"
                "/home/ubuntu/Retrieval-based-Voice-Conversion-WebUI"
            ),
        },
        "signature": "/home/ubuntu/uvr_app.py",
    },
    "singing_separate": {
        "name": "Male / Female Singing Separation", "port": 7873, "route": "/singing-separate/",
        "minimum_free_vram_mib": 7000,
        "cwd": BASE / "voice-separation/msst", "python": BASE / "voice-separation/.venv/bin/python",
        "args": ["/home/ubuntu/male_female_singing_app.py"],
        "environment": {
            "PYTHONPATH": "/home/ubuntu/voice-separation/msst",
            "BS_ROFORMER_CONFIG": "/home/ubuntu/voice-separation/models/male-female-singing/config.yaml",
            "BS_ROFORMER_CHECKPOINT": "/home/ubuntu/voice-separation/models/male-female-singing/male_female_singing.ckpt",
        },
        "signature": "/home/ubuntu/male_female_singing_app.py",
    },
    "speech_separate": {
        "name": "Speech Separation", "port": 7872, "route": "/speech-separate/",
        "minimum_free_vram_mib": 5000,
        "cwd": BASE / "voice-separation", "python": BASE / "voice-separation/.venv/bin/python",
        "args": ["/home/ubuntu/sepformer_test_app.py"],
        "environment": {
            "SPEECHBRAIN_CACHE_DIR": "/home/ubuntu/voice-separation/models/sepformer",
        },
        "signature": "/home/ubuntu/sepformer_test_app.py",
    },
    "write": {
        "name": "Fynlop AI Writer Studio", "port": 7869, "route": "/write/",
        "minimum_free_vram_mib": 0,
        "cwd": BASE, "python": RVC / ".venv/bin/python",
        "args": ["/home/ubuntu/qwen_writer.py"],
        "signature": "/home/ubuntu/qwen_writer.py",
        "dependency_url": "http://127.0.0.1:11434/api/tags",
    },
    "audiogen": {
        "name": "AudioGen", "port": 7870, "route": "/audiogen/",
        "minimum_free_vram_mib": 7000,
        "cwd": BASE, "python": BASE / "AudioCraft-venv/bin/python",
        "args": ["/home/ubuntu/audiogen_app.py"],
        "signature": "/home/ubuntu/audiogen_app.py",
        "external_log": BASE / "audiogen.log",
    },
    "musicgen": {
        "name": "MusicGen Medium", "port": 7871, "route": "/musicgen/",
        "minimum_free_vram_mib": 7000,
        "cwd": BASE, "python": BASE / "AudioCraft-venv/bin/python",
        "args": ["/home/ubuntu/musicgen_app.py"],
        "signature": "/home/ubuntu/musicgen_app.py",
        "external_log": BASE / "musicgen.log",
    },
}


def emit(value):
    print(json.dumps(value, separators=(",", ":")))


def audit(operation, app_id):
    log_path = Path.home() / ".local/state/fynlop/admin.log"
    log_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    line = f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} actor={getpass.getuser()} operation={operation} application={app_id}\n"
    descriptor = os.open(log_path, os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "a", encoding="utf-8") as log_file:
        log_file.write(line)


def app_for(app_id):
    if app_id not in APPLICATIONS:
        raise ValueError("Unknown application identifier.")
    return APPLICATIONS[app_id]


def service_name(app_id):
    return APPLICATIONS[app_id].get("service_unit", f"{SERVICE_PREFIX}{app_id}.service")


def service_state(app_id):
    result = subprocess.run(
        ["systemctl", "show", service_name(app_id), "--property=ActiveState,SubState,Result,ExecMainStatus"],
        text=True, capture_output=True, check=False,
    )
    values = {}
    for line in result.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    return values, result.returncode == 0


def health(app):
    try:
        health_path = app.get("health_path", "/")
        request = urllib.request.Request(
            f"http://127.0.0.1:{app['port']}{health_path}",
            headers={"User-Agent": "Fynlop-Health/1"},
        )
        with urllib.request.urlopen(request, timeout=2) as response:
            code = response.status
    except urllib.error.HTTPError as error:
        code = error.code
    except (OSError, TimeoutError):
        code = 0
    dependency_ok = True
    dependency_error = None
    dependency_url = app.get("dependency_url")
    if dependency_url:
        try:
            with urllib.request.urlopen(dependency_url, timeout=2) as response:
                dependency_ok = response.status == 200
        except (OSError, TimeoutError, urllib.error.HTTPError) as error:
            dependency_ok = False
            dependency_error = f"Required local model service unavailable: {error}"
    return code, code in (200, 204), dependency_ok, dependency_error


def matching_processes(app_id):
    signature = APPLICATIONS[app_id]["signature"]
    matches = []
    for process in psutil.process_iter(["pid", "cmdline", "name"]):
        try:
            command = process.info.get("cmdline") or []
            if any(signature in argument for argument in command):
                matches.append(process)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return matches


def app_status(app_id):
    app = app_for(app_id)
    unit, unit_found = service_state(app_id)
    http_code, responsive, dependency_ok, dependency_error = health(app)
    processes = matching_processes(app_id)
    active = unit.get("ActiveState", "inactive")

    if responsive and dependency_ok:
        state = "running"
    elif active == "activating":
        state = "starting"
    elif active == "deactivating":
        state = "stopping"
    elif active == "failed":
        state = "failed"
    elif processes:
        age_seconds = min(
            (time.time() - process.create_time() for process in processes),
            default=0,
        )
        startup_timeout = app.get("startup_timeout_seconds", 90)
        state = "failed" if dependency_error or age_seconds >= startup_timeout else "starting"
    else:
        state = "stopped"

    error = dependency_error
    if state == "failed":
        error = unit.get("Result") or "Service exited before passing its health check."
    elif state == "starting" and http_code:
        error = f"Application answered HTTP {http_code}, but is not ready."
    return {
        "id": app_id,
        "name": app["name"],
        "port": app["port"],
        "route": app["route"],
        "state": state,
        "running": state == "running",
        "healthy": state == "running",
        "httpStatus": http_code or None,
        "managedBySystemd": active not in ("inactive", "") and unit_found,
        "error": error,
    }


def monitoring():
    gpu = None
    try:
        output = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,memory.free,temperature.gpu",
             "--format=csv,noheader,nounits"],
            text=True, capture_output=True, check=True, timeout=5,
        ).stdout.strip().splitlines()[0]
        name, utilization, used, total, free, temperature = [part.strip() for part in output.split(",")]
        gpu = {
            "model": name,
            "utilizationPercent": int(utilization),
            "memoryUsedMiB": int(used),
            "memoryTotalMiB": int(total),
            "memoryFreeMiB": int(free),
            "temperatureC": int(temperature),
        }
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        gpu = None

    gpu_processes = []
    try:
        output = subprocess.run(
            ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader,nounits"],
            text=True, capture_output=True, check=True, timeout=5,
        ).stdout.strip()
        for line in output.splitlines():
            parts = [part.strip() for part in line.split(",", 2)]
            if len(parts) == 3:
                gpu_processes.append({"pid": int(parts[0]), "process": parts[1], "memoryMiB": int(parts[2])})
    except (OSError, subprocess.SubprocessError, ValueError):
        pass

    memory = psutil.virtual_memory()
    disk = psutil.disk_usage("/")
    return {
        "gpu": gpu,
        "gpuProcesses": gpu_processes,
        "cpuPercent": psutil.cpu_percent(interval=0.25),
        "ramUsedMiB": round(memory.used / 1048576),
        "ramTotalMiB": round(memory.total / 1048576),
        "ramAvailableMiB": round(memory.available / 1048576),
        "diskUsedGiB": round(disk.used / 1073741824, 1),
        "diskTotalGiB": round(disk.total / 1073741824, 1),
        "diskFreeGiB": round(disk.free / 1073741824, 1),
        "uptimeSeconds": max(0, int(time.time() - psutil.boot_time())),
    }


def status():
    apps = [app_status(app_id) for app_id in APPLICATIONS]
    return {
        "applications": apps,
        "monitoring": monitoring(),
    }


def check_resources(app):
    telemetry = monitoring()
    gpu = telemetry["gpu"]
    required = app["minimum_free_vram_mib"]
    if gpu is None:
        return {
            "ok": False,
            "error": "GPU telemetry is unavailable; refusing an unverified GPU launch.",
        }
    if gpu["memoryFreeMiB"] < required:
        return {
            "ok": False,
            "error": f"Insufficient free VRAM: {gpu['memoryFreeMiB']} MiB available; this application requires at least {required} MiB free.",
            "requiredFreeVramMiB": required,
            "availableFreeVramMiB": gpu["memoryFreeMiB"],
        }
    return None


def run_app(app_id):
    app = app_for(app_id)
    executable = str(app["python"])
    if not Path(executable).exists() or not Path(app["cwd"]).is_dir():
        print(f"Application installation is incomplete: {app['name']}", file=sys.stderr)
        raise SystemExit(2)
    environment = os.environ.copy()
    environment.update(app.get("environment", {}))
    os.chdir(app["cwd"])
    os.execve(executable, [executable, *app["args"]], environment)


def action(operation, app_id):
    app = app_for(app_id)
    audit(operation, app_id)
    current = app_status(app_id)
    if operation == "start" and current["healthy"]:
        return {"ok": True, "message": f"{app['name']} is already healthy.", "application": current}
    if operation == "start" and current["state"] == "starting":
        return {"ok": True, "message": f"{app['name']} is already starting.", "application": current}
    if operation == "start":
        resource_error = check_resources(app)
        if resource_error:
            return resource_error
    if operation in ("stop", "restart"):
        unit, _ = service_state(app_id)
        if unit.get("ActiveState") not in ("inactive", "failed", ""):
            subprocess.run(
                ["sudo", "-n", "systemctl", "stop", service_name(app_id)],
                check=True, timeout=30,
            )
        else:
            for process in matching_processes(app_id):
                try:
                    process.send_signal(signal.SIGTERM)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            for process in matching_processes(app_id):
                try:
                    process.wait(timeout=12)
                except (psutil.NoSuchProcess, psutil.TimeoutExpired):
                    if process.is_running():
                        return {"ok": False, "error": f"{app['name']} did not stop cleanly."}
        if operation == "stop":
            return {"ok": True, "message": f"Stop requested for {app['name']}."}
        resource_error = check_resources(app)
        if resource_error:
            return resource_error
    elif operation == "start" and service_state(app_id)[0].get("ActiveState") == "failed":
        subprocess.run(
            ["sudo", "-n", "systemctl", "reset-failed", service_name(app_id)],
            check=True, timeout=10,
        )
    subprocess.run(
        ["sudo", "-n", "systemctl", "start", service_name(app_id)],
        check=True, timeout=30,
    )
    return {"ok": True, "message": f"Start requested for {app['name']}."}


def logs(app_id, count):
    app_for(app_id)
    count = max(1, min(int(count), 300))
    app = APPLICATIONS[app_id]
    result = subprocess.run(
        ["sudo", "-n", "journalctl", "-u", service_name(app_id),
         "-n", str(count), "--no-pager", "-o", "cat"],
        text=True, capture_output=True, check=False, timeout=10,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Unable to read service logs.")
    lines = result.stdout.splitlines()
    if not lines and app.get("external_log") and app["external_log"].is_file():
        with app["external_log"].open("r", encoding="utf-8", errors="replace") as log_file:
            lines = list(deque(log_file, maxlen=count))
    redacted = [
        re.sub(r"(?i)(aws_secret_access_key|api[_-]?key|password|token)(\s*[=:]\s*)\S+", r"\1\2[redacted]", line)
        for line in lines
    ]
    return {"applicationId": app_id, "lines": redacted, "managedLogsAvailable": bool(lines)}


def main(argv):
    if argv == ["status"]:
        emit(status())
        return
    if len(argv) == 2 and argv[0] == "run-app":
        run_app(argv[1])
        return
    if len(argv) == 3 and argv[0] == "action" and argv[1] in ("start", "stop", "restart"):
        emit(action(argv[1], argv[2]))
        return
    if len(argv) == 3 and argv[0] == "logs":
        emit(logs(argv[1], argv[2]))
        return
    raise ValueError("Unsupported management operation.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Exception as error:
        emit({"error": str(error)})
        raise SystemExit(1)
