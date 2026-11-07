[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [ValidateNotNullOrEmpty()]
    [string]$Prompt,

    [ValidateSet('Interactive', 'Exec')]
    [string]$Mode = 'Interactive',

    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$result = [ordered]@{
    model     = '9Router'
    rationale = '9Router chọn model cho Codex theo task và quota.'
}

Write-Host "[9Router] Codex model tự chọn" -ForegroundColor Cyan
Write-Host $result.rationale

if ($DryRun) {
    $result | ConvertTo-Json -Compress
    return
}

if ($Mode -eq 'Exec') {
    & codex exec -C $repoRoot $Prompt
}
else {
    & codex -C $repoRoot $Prompt
}

exit $LASTEXITCODE
