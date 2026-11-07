param(
    [string]$Agent = "Codex",
    [string]$Result,
    [string]$Message,
    [switch]$DryRun
)

$ErrorActionPreference = "Continue"

function Write-Diagnostic {
    param([string]$Text)
    try {
        [Console]::Error.WriteLine($Text)
    } catch {
        # Fail open
    }
}

function Exit-Script {
    param([int]$Code = 0)
    if ([System.Environment]::CommandLine -like "*notify-telegram.ps1*") {
        [System.Environment]::Exit($Code)
    } else {
        exit $Code
    }
}

# 1. Nhận stdin nếu được pipe tới và chưa có $Message qua tham số
$stdinText = ""
if ([string]::IsNullOrWhiteSpace($Message) -and [System.Console]::IsInputRedirected) {
    try {
        $stdinText = ($input | Out-String).Trim()
    } catch {
        # Fail open
    }
}

# 2. Rút trích metadata từ stdin JSON (nếu có), không ghi lại hoặc gửi toàn bộ payload
$hookEvent = $null
$hookStatus = $null
if (-not [string]::IsNullOrWhiteSpace($stdinText) -and $stdinText -ne "null") {
    try {
        $parsed = $stdinText | ConvertFrom-Json
        if ($parsed) {
            if ($parsed.PSObject.Properties['event']) {
                $hookEvent = [string]$parsed.event
            }
            if ($parsed.PSObject.Properties['status']) {
                $hookStatus = [string]$parsed.status
            }
        }
    } catch {
        # Bỏ qua lỗi parse JSON từ stdin
    }
}

# 3. Xác định kết quả và thông tin phase/state
$resolvedResult = $Result
if ([string]::IsNullOrWhiteSpace($resolvedResult)) {
    if (-not [string]::IsNullOrWhiteSpace($hookStatus)) {
        $resolvedResult = $hookStatus
    } elseif (-not [string]::IsNullOrWhiteSpace($hookEvent)) {
        $resolvedResult = $hookEvent
    } else {
        $resolvedResult = "completed"
    }
}

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
$projectName = Split-Path $repoRoot -Leaf
if ([string]::IsNullOrWhiteSpace($projectName)) {
    $projectName = "robot_service"
}

$statePath = Join-Path $repoRoot ".ai-flow/STATE.json"
$flowPhase = $null
$flowStatus = $null
if (Test-Path -LiteralPath $statePath) {
    try {
        $stateContent = Get-Content -LiteralPath $statePath -Raw -Encoding UTF8 | ConvertFrom-Json
        if ($stateContent) {
            $flowPhase = [string]$stateContent.phase
            $flowStatus = [string]$stateContent.status
        }
    } catch {
        # Bỏ qua lỗi đọc state
    }
}

$timestamp = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")

# Soạn nội dung thông báo
$msgLines = @()
$msgLines += "[$projectName] Thông báo từ $Agent"
if (-not [string]::IsNullOrWhiteSpace($flowPhase)) {
    $phaseStr = "Phase: $flowPhase"
    if (-not [string]::IsNullOrWhiteSpace($flowStatus)) {
        $phaseStr += " ($flowStatus)"
    }
    $msgLines += "- $phaseStr"
}
$msgLines += "- Kết quả: $resolvedResult"
$msgLines += "- Thời gian: $timestamp"

if (-not [string]::IsNullOrWhiteSpace($Message)) {
    $msgLines += "- Chi tiết: $Message"
}

$finalText = ($msgLines -join "`n").Trim()
if ($finalText.Length -gt 4000) {
    $finalText = $finalText.Substring(0, 3990) + "... [cắt ngắn]"
}

# 4. Đọc token và chat ID từ Process environment, fallback sang User environment
$botToken = [System.Environment]::GetEnvironmentVariable("TELEGRAM_BOT_TOKEN", "Process")
if ([string]::IsNullOrWhiteSpace($botToken)) {
    $botToken = [System.Environment]::GetEnvironmentVariable("TELEGRAM_BOT_TOKEN", "User")
}

$chatId = [System.Environment]::GetEnvironmentVariable("TELEGRAM_CHAT_ID", "Process")
if ([string]::IsNullOrWhiteSpace($chatId)) {
    $chatId = [System.Environment]::GetEnvironmentVariable("TELEGRAM_CHAT_ID", "User")
}

# Xử lý chế độ DryRun
if ($DryRun) {
    Write-Output "[DRY-RUN] Thông báo Telegram:"
    Write-Output $finalText
    if ([string]::IsNullOrWhiteSpace($botToken) -or [string]::IsNullOrWhiteSpace($chatId)) {
        Write-Warning "Thiếu biến môi trường TELEGRAM_BOT_TOKEN hoặc TELEGRAM_CHAT_ID (Dry-run bỏ qua gửi mạng)."
    }
    Exit-Script 0
}

# Kiểm tra biến môi trường trong chế độ gửi thực tế
if ([string]::IsNullOrWhiteSpace($botToken) -or [string]::IsNullOrWhiteSpace($chatId)) {
    Write-Diagnostic "WARNING: Thiếu biến môi trường TELEGRAM_BOT_TOKEN hoặc TELEGRAM_CHAT_ID. Bỏ qua gửi thông báo Telegram."
    Write-Output "{}"
    Exit-Script 0
}

# 5. Gửi thông báo tới Telegram qua HTTPS POST sendMessage
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

    $payload = @{
        chat_id = $chatId
        text    = $finalText
    }
    $jsonBody = $payload | ConvertTo-Json -Compress
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($jsonBody)
    $uri = "https://api.telegram.org/bot$botToken/sendMessage"

    $response = Invoke-RestMethod -Uri $uri -Method Post -ContentType "application/json; charset=utf-8" -Body $bytes -TimeoutSec 10
    if ($null -ne $response -and $response.ok -eq $true) {
        Write-Diagnostic "Telegram: ok = true"
    } else {
        Write-Diagnostic "WARNING: Telegram API trả về phản hồi không thành công."
    }
} catch {
    # Fail open: không làm gián đoạn tác vụ chính và không để lộ token
    $errMsg = $_.Exception.Message
    if (-not [string]::IsNullOrWhiteSpace($botToken)) {
        $errMsg = $errMsg -replace [regex]::Escape($botToken), "******"
    }
    $errMsg = $errMsg -replace "bot\d+:[A-Za-z0-9_-]+", "bot******"
    Write-Diagnostic "WARNING: Không thể gửi thông báo Telegram: $errMsg"
}

Write-Output "{}"
Exit-Script 0