# Local IDT demonstration. Keep the session open and stop it with Ctrl+C.
[CmdletBinding()]
param(
    [ValidateRange(1024, 65535)][int]$Port = 7860,
    [switch]$Offline
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$settings = @{
    SMC_RUNS = Join-Path $root 'output\idt\surveys'
    GRADIO_ANALYTICS_ENABLED = 'False'
    GRADIO_SERVER_NAME = '127.0.0.1'
    GRADIO_SERVER_PORT = [string]$Port
    GRADIO_SHARE = 'False'
    OPENBLAS_NUM_THREADS = '1'
}
$prior = @{}
Push-Location -LiteralPath $root
try {
    foreach ($key in $settings.Keys) {
        $prior[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
        [Environment]::SetEnvironmentVariable($key, $settings[$key], 'Process')
    }
    $options = @('run', '--frozen')
    if ($Offline) { $options += '--offline' }
    Write-Host "After startup, open http://127.0.0.1:$Port/ and choose Kolar tomato."
    Write-Host 'Planned survey | 30 stops | seed 7'
    & uv @options --with gradio==6.32.0 python -u huggingface_space/app.py
    if ($LASTEXITCODE -ne 0) { throw "Simulator exited with code $LASTEXITCODE. Check the port and the uv dependency cache." }
}
finally {
    foreach ($key in $prior.Keys) {
        [Environment]::SetEnvironmentVariable($key, $prior[$key], 'Process')
    }
    Pop-Location
}
