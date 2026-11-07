param(
    [string]$Manifest = ".ai-flow/DEEPSEEK_TASK.json",
    [string]$Model = "deepseek-chat",
    [int]$CliTimeout = 45,
    [string]$CredentialFile = "$env:APPDATA\DeepSeekCLI\credential.xml",
    [string]$ResponseFile = "",
    [switch]$Via9Router,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../../../..")).Path
$executor = Join-Path $PSScriptRoot "deepseek_executor.py"
$venvPython = Join-Path $repoRoot "AI ADAM/venv/Scripts/python.exe"
$python = if (Test-Path -LiteralPath $venvPython) { $venvPython } else { (Get-Command python -ErrorAction Stop).Source }

$arguments = @(
    $executor,
    "--repo-root", $repoRoot,
    "--manifest", $Manifest,
    "--model", $Model,
    "--cli-timeout", "$CliTimeout"
)
if ($DryRun) {
    $arguments += "--dry-run"
}
if ($Via9Router) {
    $arguments += "--via-9router"
}
if (-not [string]::IsNullOrWhiteSpace($ResponseFile)) {
    $arguments += @("--response-file", $ResponseFile)
}

$needsCredential = -not $DryRun -and -not $Via9Router -and [string]::IsNullOrWhiteSpace($ResponseFile)
try {
    if ($needsCredential) {
        if (-not (Test-Path -LiteralPath $CredentialFile)) {
            throw "Không tìm thấy DeepSeek credential DPAPI: $CredentialFile"
        }
        $credential = Import-Clixml -LiteralPath $CredentialFile
        $apiKey = $credential.GetNetworkCredential().Password
        if ([string]::IsNullOrWhiteSpace($apiKey)) {
            throw "DeepSeek credential rỗng."
        }
        $env:DEEPSEEK_API_KEY = $apiKey
    }

    & $python @arguments
    if ($LASTEXITCODE -ne 0) {
        throw "DeepSeek backend executor kết thúc với exit code $LASTEXITCODE."
    }
}
finally {
    if ($needsCredential) {
        Remove-Item Env:DEEPSEEK_API_KEY -ErrorAction SilentlyContinue
    }
    $apiKey = $null
    $credential = $null
}
