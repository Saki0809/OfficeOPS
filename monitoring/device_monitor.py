"""
OfficeOps AI - Live Device Monitoring Agent (psutil).

Collects real CPU, RAM, Disk, available memory, and network connectivity
from the host machine and sends periodic heartbeats to FastAPI.

Usage:
    python device_monitor.py --api-url http://localhost:8000 --interval 10
    python device_monitor.py --device-id DEV-SAKETH-LAP101 --employee-email saketh@officeops.ai
"""

from __future__ import annotations

import argparse
import os
import platform
import socket
import sys
import time
from datetime import datetime, timezone

import httpx
import psutil


def check_network(host: str = "1.1.1.1", port: int = 53, timeout: float = 2.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        # Fallback: verify at least one non-loopback NIC is up
        stats = psutil.net_if_stats()
        return any(st.isup and name.lower() not in ("lo", "loopback") for name, st in stats.items())


def collect_metrics(device_identifier: str, employee_email: str | None = None) -> dict:
    hostname = socket.gethostname()
    cpu_percent = psutil.cpu_percent(interval=0.5)
    vm = psutil.virtual_memory()
    disk_path = "C:\\" if platform.system() == "Windows" else "/"
    disk = psutil.disk_usage(disk_path)
    net_ok = check_network()
    return {
        "device_identifier": device_identifier,
        "hostname": hostname,
        "cpu_percent": round(float(cpu_percent), 1),
        "ram_percent": round(float(vm.percent), 1),
        "disk_percent": round(float(disk.percent), 1),
        "available_memory_gb": round(float(vm.available) / (1024 ** 3), 2),
        "network_connected": net_ok,
        "os_info": f"{platform.system()} {platform.release()}",
        "assigned_employee_email": employee_email,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="OfficeOps AI Device Heartbeat Monitor")
    parser.add_argument("--api-url", default=os.getenv("OFFICEOPS_API_URL", "http://localhost:8000"))
    parser.add_argument("--device-id", default=os.getenv("OFFICEOPS_DEVICE_ID", f"DEV-{socket.gethostname().upper()}"))
    parser.add_argument("--employee-email", default=os.getenv("OFFICEOPS_EMPLOYEE_EMAIL", "saketh@officeops.ai"))
    parser.add_argument("--interval", type=int, default=int(os.getenv("OFFICEOPS_INTERVAL_SECONDS", "10")))
    parser.add_argument("--api-key", default=os.getenv("DEVICE_MONITOR_API_KEY", ""), help="Optional X-Device-Key header value.")
    parser.add_argument("--once", action="store_true", help="Send a single heartbeat and exit.")
    args = parser.parse_args()

    endpoint = f"{args.api_url.rstrip('/')}/api/devices/heartbeat"
    headers = {"X-Device-Key": args.api_key} if args.api_key else {}
    print(f"[OfficeOps Monitor] Starting on {socket.gethostname()} ({args.device_id})")
    print(f"[OfficeOps Monitor] Target: {endpoint} | Interval: {args.interval}s")

    with httpx.Client(timeout=10.0) as client:
        while True:
            payload = collect_metrics(args.device_id, args.employee_email)
            try:
                resp = client.post(endpoint, json=payload, headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    print(
                        f"[{payload['timestamp']}] CPU={payload['cpu_percent']}% "
                        f"RAM={payload['ram_percent']}% Disk={payload['disk_percent']}% "
                        f"Free={payload['available_memory_gb']}GB Net={payload['network_connected']} "
                        f"-> Health={data.get('health_status')}"
                    )
                else:
                    print(f"[ERROR] HTTP {resp.status_code}: {resp.text[:200]}", file=sys.stderr)
            except httpx.RequestError as exc:
                print(f"[ERROR] Could not send heartbeat: {exc}", file=sys.stderr)

            if args.once:
                return 0
            time.sleep(max(2, args.interval))


if __name__ == "__main__":
    raise SystemExit(main())
