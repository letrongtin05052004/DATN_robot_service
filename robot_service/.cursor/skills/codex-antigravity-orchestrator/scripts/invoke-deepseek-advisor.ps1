param(
    [string]$Manifest = ".ai-flow/DEEPSEEK_ADVISORY_TASK.json",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "../../../..")).Path
$manifestPath = if ([IO.Path]::IsPathRooted($Manifest)) {
    [IO.Path]::GetFullPath($Manifest)
} else {
    [IO.Path]::GetFullPath((Join-Path $repoRoot $Manifest))
}

$repoPrefix = $repoRoot.TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
if (-not $manifestPath.StartsWith($repoPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Advisory manifest phải nằm trong repo: $Manifest"
}
if (-not (Test-Path -LiteralPath $manifestPath)) {
    throw "Không tìm thấy advisory manifest: $manifestPath"
}

$spec = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
if ([int]$spec.version -ne 1) {
    throw "Advisory manifest version không được hỗ trợ."
}
if ($spec.stage -notin @("planning", "verification", "repair")) {
    throw "stage phải là planning, verification hoặc repair."
}
if ([string]::IsNullOrWhiteSpace([string]$spec.task)) {
    throw "Advisory task không được rỗng."
}

$contextFiles = @($spec.context_files)
if ($contextFiles.Count -lt 1 -or $contextFiles.Count -gt 12) {
    throw "context_files phải có từ 1 đến 12 file."
}

$maxInputChars = if ($null -ne $spec.max_input_chars) { [int]$spec.max_input_chars } else { 18000 }
$maxFileChars = if ($null -ne $spec.max_file_chars) { [int]$spec.max_file_chars } else { 5000 }
$maxOutputTokens = if ($null -ne $spec.max_output_tokens) { [int]$spec.max_output_tokens } else { 800 }
$reasoningEffort = if ($null -ne $spec.reasoning_effort) { [string]$spec.reasoning_effort } else { "none" }

if ($maxInputChars -lt 1000 -or $maxInputChars -gt 28000) {
    throw "max_input_chars phải trong khoảng 1000..28000."
}
if ($maxFileChars -lt 500 -or $maxFileChars -gt $maxInputChars) {
    throw "max_file_chars phải trong khoảng 500..max_input_chars."
}
if ($maxOutputTokens -lt 300 -or $maxOutputTokens -gt 2000) {
    throw "max_output_tokens phải trong khoảng 300..2000."
}
if ($reasoningEffort -notin @("none", "low", "high", "max")) {
    throw "reasoning_effort không hợp lệ."
}

$helper = Join-Path $repoRoot ".cursor/skills/deepseek-codex-helper/scripts/invoke-deepseek-helper.py"
$venvPython = Join-Path $repoRoot "AI ADAM/venv/Scripts/python.exe"
$python = if (Test-Path -LiteralPath $venvPython) { $venvPython } else { (Get-Command python -ErrorAction Stop).Source }

$arguments = @(
    $helper,
    "--repo-root", $repoRoot,
    "--task", [string]$spec.task,
    "--max-input-chars", "$maxInputChars",
    "--max-file-chars", "$maxFileChars",
    "--max-output-tokens", "$maxOutputTokens",
    "--reasoning-effort", $reasoningEffort
)
foreach ($contextFile in $contextFiles) {
    $arguments += @("--context-file", [string]$contextFile)
}
if ($DryRun) {
    $arguments += "--dry-run"
}

$outputLines = @(& $python @arguments)
$exitCode = $LASTEXITCODE
$jsonText = $outputLines -join "`n"
if ([string]::IsNullOrWhiteSpace($jsonText)) {
    throw "DeepSeek advisor không trả JSON (exit $exitCode)."
}

try {
    $parsed = $jsonText | ConvertFrom-Json
} catch {
    throw "DeepSeek advisor trả output không phải JSON hợp lệ (exit $exitCode)."
}

$parsed | Add-Member -NotePropertyName "advisory_stage" -NotePropertyValue ([string]$spec.stage) -Force
$parsed | Add-Member -NotePropertyName "mode" -NotePropertyValue $(if ($DryRun) { "dry_run" } else { "live" }) -Force
$parsed | Add-Member -NotePropertyName "generated_at_utc" -NotePropertyValue ([DateTime]::UtcNow.ToString("o")) -Force
if ($DryRun -and $null -ne $parsed.payload) {
    $parsed.PSObject.Properties.Remove("payload")
}

$safeStage = [string]$spec.stage
$outputPath = Join-Path $repoRoot ".ai-flow/DEEPSEEK_$($safeStage.ToUpperInvariant())_ADVISORY.json"
[IO.File]::WriteAllText($outputPath, ($parsed | ConvertTo-Json -Depth 12) + "`n", [Text.UTF8Encoding]::new($false))

if ($exitCode -eq 6 -and $parsed.status -eq "disabled") {
    Write-Warning "DeepSeek advisor đang bị tắt; Codex tiếp tục trực tiếp."
    Write-Output $outputPath
    exit 0
}
if ($exitCode -ne 0) {
    throw "DeepSeek advisor thất bại với exit code $exitCode. Xem $outputPath"
}

Write-Output "DeepSeek advisory đã lưu: $outputPath"
