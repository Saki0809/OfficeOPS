# OfficeOps AI Device Monitoring Agent

Lightweight Python `psutil` heartbeat client that sends real CPU, RAM, Disk, available memory, and network connectivity telemetry to the FastAPI backend.

## Install
```bash
pip install -r requirements.txt
```

## Run
```bash
python device_monitor.py --api-url http://localhost:8000 --device-id DEV-MY-LAPTOP --employee-email saketh@officeops.ai --interval 10
```

## Demo 3: Offline Detection & Recovery
1. Start the monitor script and watch your device appear **online** on `/devices`.
2. Stop the script (`Ctrl+C`) and wait for `DEVICE_OFFLINE_SECONDS` (default 60s).
3. Refresh `/devices` or ask the Voice Assistant: *"Are any devices offline?"* — the device turns **offline** with an activity log entry and notification.
4. Restart the script — the device automatically recovers and logs `device_recovered`.
