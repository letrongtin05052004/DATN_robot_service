# Script PowerShell theo dõi thời gian thực phiên trò chuyện và STT của AI ADAM
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$robotServiceDir = Split-Path $PSScriptRoot -Parent
$logFile = Join-Path $robotServiceDir "log\voice_listener.log"

if (-not (Test-Path $logFile)) {
    New-Item -ItemType File -Path $logFile -Force | Out-Null
}

Clear-Host
Write-Host "==========================================================================" -ForegroundColor Cyan
Write-Host " 🤖 AI ADAM - LIVE CONVERSATION MONITOR (STT & ROBOT CHAT SESSION)" -ForegroundColor Yellow
Write-Host " File Log: $logFile" -ForegroundColor DarkGray
Write-Host " (Nhấn Ctrl+C để thoát)" -ForegroundColor DarkGray
Write-Host "==========================================================================" -ForegroundColor Cyan
Write-Host ""

Get-Content -Path $logFile -Wait -Tail 30 -Encoding UTF8 | ForEach-Object {
    $line = $_
    if ($line -match "USER QUESTION|Heard from MQTT") {
        Write-Host $line -ForegroundColor Cyan
    }
    elseif ($line -match "ROBOT ANSWER|Activated conversation") {
        Write-Host $line -ForegroundColor Green
    }
    elseif ($line -match "Wake Word|WAKING UP") {
        Write-Host $line -ForegroundColor Yellow
    }
    elseif ($line -match "Goodbye|Deactivating|Timed out") {
        Write-Host $line -ForegroundColor Magenta
    }
    elseif ($line -match "error|Error|Unknown speech") {
        Write-Host $line -ForegroundColor Red
    }
    else {
        Write-Host $line -ForegroundColor Gray
    }
}
