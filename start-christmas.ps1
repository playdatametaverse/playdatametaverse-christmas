param(
    [string]$PythonPath = $env:CAMPUS_PYTHON_PATH,
    [string]$DatabaseContainer = $env:CAMPUS_DB_CONTAINER
)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not $PythonPath) { $PythonPath = Join-Path $PSScriptRoot '.venv\Scripts\python.exe' }
if (-not (Test-Path -LiteralPath $PythonPath)) { throw 'Python runtime missing. Create .venv or set CAMPUS_PYTHON_PATH.' }
# Optional: start an existing local DB container without creating/resetting a DB.
# Leave CAMPUS_DB_CONTAINER empty when the DB is managed externally.
if ($DatabaseContainer) {
    $dockerCommand = Get-Command docker.exe -ErrorAction SilentlyContinue
    if ($dockerCommand) { $docker = $dockerCommand.Source }
    else {
        $docker = Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\resources\bin\docker.exe'
        if (-not (Test-Path -LiteralPath $docker)) { $docker = Join-Path $env:ProgramFiles 'Docker\Docker\resources\bin\docker.exe' }
    }
    if (-not (Test-Path -LiteralPath $docker)) { throw 'Docker CLI missing. Start the database separately or install Docker Desktop.' }
    & $docker start $DatabaseContainer
    if ($LASTEXITCODE -ne 0) { throw 'The configured existing DB container could not start. Open Docker Desktop and try again.' }
    $ready = $false
    for ($attempt=0; $attempt -lt 30; $attempt++) {
        & $docker exec $DatabaseContainer pg_isready -q
        if ($LASTEXITCODE -eq 0) { $ready = $true; break }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) { throw 'PostgreSQL did not become ready.' }
}
& $PythonPath (Join-Path $PSScriptRoot 'run-split.py')
exit $LASTEXITCODE
