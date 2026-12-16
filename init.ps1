$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $env:NEXT_TELEMETRY_DISABLED = '1'
    uv sync --locked
    if ($LASTEXITCODE) { throw 'uv sync failed' }
    npm.cmd ci --no-audit --no-fund
    if ($LASTEXITCODE) { throw 'npm ci failed' }
    & .\make.cmd check
    if ($LASTEXITCODE) { throw 'Verification failed' }
} finally {
    Pop-Location
}
