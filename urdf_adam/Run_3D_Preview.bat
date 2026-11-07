@echo off
cd /d "D:\urdf_adam"
echo ====================================================
echo Dang khoi dong 3D Viewer cho Robot Adam tren cong 8000...
echo Dia chi xem tren trinh duyet: http://localhost:8000/preview.html
echo (Neu muon tat server, nhan Ctrl + C trong cua so nay)
echo ====================================================
timeout /t 1 >nul
start http://localhost:8000/preview.html
python -m http.server 8000
pause
