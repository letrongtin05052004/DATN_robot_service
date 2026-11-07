# Script dong bo Audio_service sang Raspberry Pi 5
# Dung mDNS hostname pi5.local thay cho IP co dinh, va pin host key rieng
# cho Pi qua HostKeyAlias=robot-pi5 + repo .ssh_known_hosts (khong dung
# ~/.ssh/known_hosts toan cuc).
$PI_USER = "pi5"
$PI_HOST = "pi5.local"
$PI_DEST = "/home/pi5/Audio_service/"
$PI_HOST_KEY_ALIAS = "robot-pi5"

# Repo-root .ssh_known_hosts: script nam trong Audio_service/, nen repo root
# la parent cua $PSScriptRoot. Dung duong dan tuyet doi de chay tu cwd bat ky.
$RepoRoot = Split-Path -Parent $PSScriptRoot
$KnownHostsFile = Join-Path $RepoRoot ".ssh_known_hosts"

if (-not (Test-Path -LiteralPath $KnownHostsFile -PathType Leaf)) {
    Write-Host "`n[THAT BAI] Khong tim thay repo known_hosts: $KnownHostsFile" -ForegroundColor Red
    Write-Host "Script fail-closed: can file nay de pin host key Pi (alias $PI_HOST_KEY_ALIAS)." -ForegroundColor Red
    Write-Host "Tao file voi key ED25519 da xac minh cua Pi truoc khi chay lai." -ForegroundColor Yellow
    exit 1
}

$SshOptions = @(
    "-o", "HostKeyAlias=$PI_HOST_KEY_ALIAS",
    "-o", "UserKnownHostsFile=$KnownHostsFile",
    "-o", "StrictHostKeyChecking=yes"
)

Write-Host "Dang copy cac file Audio_service da cap nhat sang Pi 5 ($PI_USER@$PI_HOST)..." -ForegroundColor Cyan

# Chay tu $PSScriptRoot de khong phu thuoc cwd hien tai.
Push-Location $PSScriptRoot
try {
    scp @SshOptions -r config.py asound.conf setup_alsa.py audio_hardware.py test_mic_record.py check_db.py main.py alsa-mic-init.service audio-service.service README.md Readme.txt tests "${PI_USER}@${PI_HOST}:${PI_DEST}"
    $ScpExit = $LASTEXITCODE
} finally {
    Pop-Location
}

if ($ScpExit -eq 0) {
    Write-Host "`n[THANH CONG] Da cap nhat toan bo code sang /home/pi5/Audio_service/!" -ForegroundColor Green
    Write-Host "Cac buoc tiep theo tren Pi 5:" -ForegroundColor Yellow
    Write-Host "  1. sudo python3 setup_alsa.py"
    Write-Host "  2. sudo systemctl status audio-service.service"
    Write-Host "  3. python3 test_mic_record.py"
} else {
    Write-Host "`n[THAT BAI] Khong the scp sang Pi 5. Vui long kiem tra ket noi mang, mDNS (pi5.local) va mat khau Pi 5." -ForegroundColor Red
    exit 1
}
