param([Parameter(Mandatory=$true)][string]$Source,[Parameter(Mandatory=$true)][string]$Destination)
. "$PSScriptRoot/common.ps1"
Import-LocalConfig
if (Test-Path (Join-Path $env:DATA_DIR 'server.json')) { throw 'Stop the application before restoring.' }
$sourceFull = [IO.Path]::GetFullPath($Source)
$destinationFull = [IO.Path]::GetFullPath($Destination)
Push-Location (Join-Path $Root 'backend')
try { Invoke-Checked uv @('run','--locked','python','-m','app.cli','restore',$sourceFull,$destinationFull) }
finally { Pop-Location }
