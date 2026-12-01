param(
    [switch]$Offline,
    [string]$PythonExe = ''
)

$ErrorActionPreference = 'Stop'

function Test-TcpPort([string] $TargetHost, [int] $Port) {
    $client = [System.Net.Sockets.TcpClient]::new()
    try {
        return $client.ConnectAsync($TargetHost, $Port).Wait(1500) -and $client.Connected
    } catch {
        return $false
    } finally {
        $client.Dispose()
    }
}

function Resolve-Python([string] $ProjectRoot, [string] $Explicit) {
    if ($Explicit -and (Test-Path -LiteralPath $Explicit -PathType Leaf)) { return $Explicit }
    if ($env:MZ_PYTHON -and (Test-Path -LiteralPath $env:MZ_PYTHON -PathType Leaf)) { return $env:MZ_PYTHON }
    $venvWin = Join-Path $ProjectRoot '.venv/Scripts/python.exe'
    if (Test-Path -LiteralPath $venvWin -PathType Leaf) { return $venvWin }
    $venvPosix = Join-Path $ProjectRoot '.venv/bin/python'
    if (Test-Path -LiteralPath $venvPosix -PathType Leaf) { return $venvPosix }
    $cmd = Get-Command python -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return $null
}

$project = Split-Path -Parent $PSScriptRoot
$python = Resolve-Python $project $PythonExe
$apiHost = if ($env:MZ_HOST) { $env:MZ_HOST } else { '127.0.0.1' }
$apiPort = if ($env:MZ_PORT) { [int]$env:MZ_PORT } else { 8194 }
$llmUrlRaw = if ($env:MZ_LLM_BASE_URL) { $env:MZ_LLM_BASE_URL } elseif ($env:MZ_MAGPIE_BASE_URL) { $env:MZ_MAGPIE_BASE_URL } else { 'http://127.0.0.1:3425' }
$llmUri = [System.Uri]$llmUrlRaw

$originalPythonPath = $env:PYTHONPATH
$env:PYTHONPATH = Join-Path $project 'src'
$failed = $false

Push-Location -LiteralPath $project
try {
    $pythonReady = $null -ne $python
    if ($pythonReady) {
        & $python --version
        $pythonReady = $LASTEXITCODE -eq 0
    }
    if ($pythonReady) { Write-Host "[OK] Python ($python)" }
    else { Write-Host '[FAIL] Python unavailable (create .venv or pass -PythonExe)'; $failed = $true }

    foreach ($tool in @('ffmpeg', 'ffprobe')) {
        if (Get-Command $tool -ErrorAction SilentlyContinue) {
            & $tool -version | Select-Object -First 1
            if ($LASTEXITCODE -eq 0) { Write-Host "[OK] $tool"; continue }
        }
        Write-Host "[FAIL] $tool unavailable"
        $failed = $true
    }

    if ($Offline) {
        Write-Host "[SKIP] LLM gateway check ($($llmUri.Host):$($llmUri.Port)) (-Offline)"
    } else {
        if (Test-TcpPort $llmUri.Host $llmUri.Port) { Write-Host "[OK] LLM gateway TCP $($llmUri.Host):$($llmUri.Port)" }
        else { Write-Host "[FAIL] LLM gateway TCP $($llmUri.Host):$($llmUri.Port) unreachable"; $failed = $true }
    }

    if ($pythonReady) {
        $hygieneScript = Join-Path $project 'scripts/check_hygiene.py'
        if (Test-Path -LiteralPath $hygieneScript -PathType Leaf) {
            & $python $hygieneScript --root $project
            if ($LASTEXITCODE -eq 0) { Write-Host '[OK] check_hygiene.py' }
            else { Write-Host '[FAIL] check_hygiene.py'; $failed = $true }
        }

        & $python -m pytest tests -q
        if ($LASTEXITCODE -eq 0) { Write-Host '[OK] pytest' }
        else { Write-Host '[FAIL] pytest'; $failed = $true }
    } else {
        Write-Host '[SKIP] pytest (Python unavailable)'
    }

    if ($Offline) {
        Write-Host "[SKIP] :$apiPort /api/health (-Offline)"
    } elseif (Test-TcpPort $apiHost $apiPort) {
        try {
            $health = Invoke-RestMethod -Uri "http://${apiHost}:${apiPort}/api/health" -TimeoutSec 4
            if ($health.status -ne 'ok' -or $health.port -ne $apiPort -or $health.fts5 -ne $true) {
                throw 'Unexpected health response'
            }
            Write-Host "[OK] :$apiPort /api/health"
        } catch {
            Write-Host ("[FAIL] :$apiPort /api/health - " + $_.Exception.Message)
            $failed = $true
        }
    } else {
        Write-Host "[SKIP] :$apiPort is not listening"
    }
} finally {
    Pop-Location
    $env:PYTHONPATH = $originalPythonPath
}

if ($failed) { exit 1 }
exit 0
