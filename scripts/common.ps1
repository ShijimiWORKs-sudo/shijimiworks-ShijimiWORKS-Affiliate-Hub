$ErrorActionPreference = 'Stop'
$env:PYTHONUTF8 = '1'
$Root = Split-Path -Parent $PSScriptRoot
function Invoke-Checked {
    param([string]$Command, [string[]]$Arguments)
    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Command failed with exit code $LASTEXITCODE" }
}
function Assert-Tools {
    foreach ($tool in @('uv','node','npm.cmd')) {
        if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) { throw "Required tool not found: $tool" }
    }
    $nodeVersion = (& node --version).Trim()
    if ($nodeVersion -ne 'v24.24.0') { throw "Node v24.24.0 required; actual: $nodeVersion" }
}
function Import-LocalConfig {
    $config = Join-Path $Root '.env'
    if (Test-Path $config) {
        foreach ($line in Get-Content -LiteralPath $config) {
            if ($line -match '^([A-Z_][A-Z_0-9]*)=(.*)$') {
                $key = $Matches[1]; $value = $Matches[2]
                if ($key -in @('APP_ENV','HOST','PORT','TIMEZONE','EXTERNAL_INTEGRATIONS_ENABLED','PAID_CALLS_ENABLED','PUBLISH_ENABLED','AI_PROVIDER','MONTHLY_BUDGET_JPY','DATA_DIR','SOURCE_ALLOWED_HOSTS')) {
                    if (-not [Environment]::GetEnvironmentVariable($key,'Process')) {
                        [Environment]::SetEnvironmentVariable($key,$value,'Process')
                    }
                }
            }
        }
    }
    if (-not $env:DATA_DIR) { $env:DATA_DIR = Join-Path $Root 'local-data' }
}
