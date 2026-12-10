param(
    [ValidateSet('up', 'down', 'clean', 'monitor', 'enterprise', 'check', 'workflow-check')]
    [string]$Action = 'up'
)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    switch ($Action) {
        'up' { docker compose up --build -d --wait }
        'down' { docker compose down }
        'clean' { docker compose down --remove-orphans }
        'monitor' { docker compose --profile monitoring up -d --wait }
        'enterprise' { docker compose --profile enterprise up --build -d --wait }
        'check' { python scripts/smoke.py }
        'workflow-check' { python scripts/workflow_smoke.py }
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Custodian AI action $Action failed with exit code $LASTEXITCODE"
    }
} finally {
    Pop-Location
}
