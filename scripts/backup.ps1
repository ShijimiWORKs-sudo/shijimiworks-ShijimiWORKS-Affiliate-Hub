. "$PSScriptRoot/common.ps1"
Import-LocalConfig
Push-Location (Join-Path $Root 'backend')
try { Invoke-Checked uv @('run','--locked','python','-m','app.cli','backup') }
finally { Pop-Location }
