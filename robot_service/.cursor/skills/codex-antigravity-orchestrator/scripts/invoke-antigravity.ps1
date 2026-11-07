param(
    [ValidateSet("Gemini 3.8 Flash (Medium)")]
    [string]$Model = "Gemini 3.8 Flash (Medium)",
    [switch]$Unattended
)

$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../../../..")).Path
$statePath = Join-Path $repoRoot ".ai-flow/STATE.json"
$requiredFiles = @(
    (Join-Path $repoRoot "AGENTS.md"),
    (Join-Path $repoRoot ".agents/rules/implementer.md"),
    (Join-Path $repoRoot ".ai-flow/REQUEST.md"),
    (Join-Path $repoRoot ".ai-flow/PLAN.md"),
    $statePath
)

foreach ($file in $requiredFiles) {
    if (-not (Test-Path -LiteralPath $file)) {
        throw "Thiếu file bắt buộc: $file"
    }
}

$state = Get-Content -LiteralPath $statePath -Raw -Encoding UTF8 | ConvertFrom-Json
if ($state.phase -notin @("implementation", "repair")) {
    throw "Không thể gọi Antigravity khi phase là '$($state.phase)'. Phase phải là implementation hoặc repair."
}

if ([int]$state.iteration -ge [int]$state.max_iterations) {
    throw "Đã đạt max_iterations; cần người dùng quyết định."
}

$agy = Get-Command agy -ErrorAction SilentlyContinue
if ($null -eq $agy) {
    throw "Không tìm thấy agy trong PATH. Hãy khởi động lại IDE/phiên Codex sau khi cài Antigravity CLI."
}

$notifierPath = Join-Path $repoRoot ".cursor/hooks/notify-telegram.ps1"

function Send-Notification {
    param(
        [string]$Result,
        [string]$Message
    )
    if (Test-Path -LiteralPath $notifierPath) {
        try {
            & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $notifierPath -Agent "Antigravity" -Result $Result -Message $Message | Out-Null
        } catch {
            Write-Warning "Không thể gửi thông báo Telegram: $_"
        }
    }
}

$prompt = @"
Đọc và tuân thủ các file sau trong workspace hiện tại:
- AGENTS.md
- .agents/rules/implementer.md
- .ai-flow/REQUEST.md
- .ai-flow/PLAN.md
- .ai-flow/STATE.json

Nếu PLAN có backend track, chỉ bắt đầu sau khi đã đọc .ai-flow/DEEPSEEK_IMPLEMENTATION.md. Thực hiện phase hiện tại theo STATE.json và chỉ sửa Flutter/integration ownership được giao cho Antigravity trong PLAN.md hoặc REVIEW.md. Không sửa backend ownership của DeepSeek, không commit, push, deploy hoặc thực hiện thao tác phá hủy. Viết báo cáo bằng tiếng Việt vào .ai-flow/IMPLEMENTATION.md. Khi mọi track đã bàn giao và integration checks đạt, đổi phase thành verification.
"@

$cliLogPath = Join-Path $repoRoot ".ai-flow/antigravity-cli.log"
$arguments = @(
    "--model", $Model,
    "--print-timeout", "1800s",
    "--log-file", $cliLogPath,
    "-p", $prompt
)
if ($Unattended) {
    $arguments += "--dangerously-skip-permissions"
}

try {
    Push-Location $repoRoot
    try {
        & $agy.Source @arguments
        if ($LASTEXITCODE -ne 0) {
            throw "Antigravity CLI kết thúc với exit code $LASTEXITCODE."
        }
    }
    finally {
        Pop-Location
    }

    $updatedState = Get-Content -LiteralPath $statePath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($updatedState.phase -ne "verification") {
        throw "Antigravity đã kết thúc nhưng phase hiện tại là '$($updatedState.phase)', không phải verification."
    }

    Send-Notification -Result "success" -Message "Antigravity hoàn tất phase $($state.phase). Phase hiện tại đã chuyển sang verification."
    Write-Output "Antigravity hoàn tất. Pipeline sẵn sàng cho Codex verification."
}
catch {
    $errSummary = $_.Exception.Message
    if ([string]::IsNullOrWhiteSpace($errSummary)) {
        $errSummary = "$_"
    }
    if ($errSummary.Length -gt 200) {
        $errSummary = $errSummary.Substring(0, 197) + "..."
    }
    Send-Notification -Result "error" -Message "Antigravity gặp lỗi trong phase $($state.phase): $errSummary"
    throw $_
}
