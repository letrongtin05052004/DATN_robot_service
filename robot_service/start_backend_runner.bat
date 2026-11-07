@echo off
cd /d "D:\robot_service\AI ADAM"
set PYTHONUNBUFFERED=1
set PYTHONUTF8=1
set MQTT_BROKER_IP=192.168.1.175
".\venv\Scripts\python.exe" robot_backend.py > "D:\robot_service\log\backend_stdout_current.log" 2> "D:\robot_service\log\backend_stderr_current.log"
