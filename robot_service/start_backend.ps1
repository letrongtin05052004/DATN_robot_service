([wmiclass]'Win32_Process').Create('cmd.exe /c D:\robot_service\start_backend_runner.bat', 'D:\robot_service\AI ADAM')
Start-Sleep -Seconds 6
Get-NetTCPConnection -LocalPort 8008, 8765 -State Listen | Format-Table LocalPort, State, OwningProcess
