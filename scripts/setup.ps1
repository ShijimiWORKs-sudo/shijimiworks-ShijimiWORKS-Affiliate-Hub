. "$PSScriptRoot/common.ps1"
Assert-Tools
if (-not (Test-Path (Join-Path $Root '.env'))) { Copy-Item (Join-Path $Root '.env.example') (Join-Path $Root '.env') }
Import-LocalConfig
if (Test-Path (Join-Path $env:DATA_DIR 'server.json')) { throw 'Stop the application before setup.' }
Push-Location (Join-Path $Root 'backend')
try {
    Invoke-Checked uv @('python','install','3.14.11')
    Invoke-Checked uv @('sync','--locked')
    if (Test-Path (Join-Path $env:DATA_DIR 'app.db')) {
        Invoke-Checked uv @('run','--locked','python','-m','app.cli','backup')
    }
    Invoke-Checked uv @('run','--locked','python','-m','app.cli','migrate')
} finally { Pop-Location }
Push-Location (Join-Path $Root 'frontend')
try {
    Invoke-Checked npm.cmd @('ci','--no-audit','--no-fund')
    Invoke-Checked npm.cmd @('run','build')
} finally { Pop-Location }
Write-Host 'Setup complete. Run scripts/start.ps1.'
