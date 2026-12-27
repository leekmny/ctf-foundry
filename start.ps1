$ErrorActionPreference = "Stop"
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
$smoke = $args -contains '-Smoke'
$servers = @()
$ports = @(8107, 5106, 8108)
$backend = Join-Path $PSScriptRoot 'backend'
$frontend = Join-Path $PSScriptRoot 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$api = 'http://127.0.0.1:8107'
$web = 'http://127.0.0.1:5106'

function Stop-PortListener {
    param([int[]]$Ports)
    # Only terminate processes started by this invocation.
    foreach ($server in $servers) {
        if (!$server.HasExited) {
            $server.Kill()
            [void]$server.WaitForExit(5000)
        }
    }
    $listeners = Get-NetTCPConnection -LocalPort $Ports -State Listen -ErrorAction SilentlyContinue
    if ($listeners) { throw "Port in use: $($listeners.LocalPort -join ', ')" }
}

function Confirm-ExitCode {
    if ($LASTEXITCODE -ne 0) { throw "Command failed with exit code $LASTEXITCODE" }
}

function Wait-ServiceReady {
    param([string]$Uri)
    do {
        foreach ($server in $servers) {
            if ($server.HasExited) { throw "Server exited with code $($server.ExitCode)" }
        }
        try {
            $response = Invoke-WebRequest -UseBasicParsing -Uri $Uri -TimeoutSec 2
            if ($response.StatusCode -eq 200) { return }
        } catch { Start-Sleep -Milliseconds 200 }
    } while ([DateTime]::UtcNow -lt $deadline)
    throw "Health check failed at $Uri"
}

Stop-PortListener -Ports $ports
Push-Location $backend
try {
    if (!(Test-Path -LiteralPath $python)) {
        if (Get-Command uv -ErrorAction SilentlyContinue) {
            uv venv --python 3.12 .venv
        } elseif (Get-Command py -ErrorAction SilentlyContinue) {
            py -3 -m venv .venv
        } else {
            python -m venv .venv
        }
        Confirm-ExitCode
    }
    $stamp = Join-Path $backend '.venv\installed.txt'
    $requirements = (Get-FileHash -Path requirements*.txt,constraints*.txt).Hash -join ':'
    if (!(Test-Path $stamp) -or (Get-Content $stamp -Raw).Trim() -ne $requirements) {
        if (Get-Command uv -ErrorAction SilentlyContinue) {
            uv pip install --python "$python" -r requirements.txt
        } else {
            & $python -m ensurepip
            Confirm-ExitCode
            & $python -m pip install -r requirements.txt
        }
        Confirm-ExitCode
        Set-Content -Encoding Ascii -Path $stamp -Value $requirements
    }
    & $python -m app.cli build-all --seed 2026 --keep-current
    Confirm-ExitCode
    Set-Location $frontend
    $vite = 'node_modules/vite/bin/vite.js'
    if (!(Test-Path $vite)) {
        npm.cmd ci
        Confirm-ExitCode
    }
    $servers += Start-Process -PassThru -WindowStyle Hidden -WorkingDirectory $backend -FilePath $python -ArgumentList '-m uvicorn app.main:app --host 127.0.0.1 --port 8107'
    $servers += Start-Process -PassThru -WindowStyle Hidden -WorkingDirectory $backend -FilePath $python -ArgumentList '-B -m uvicorn app.sandbox_app:app --host 127.0.0.1 --port 8108 --no-access-log'
    $servers += Start-Process -PassThru -WindowStyle Hidden -WorkingDirectory $frontend -FilePath 'node.exe' -ArgumentList "$vite --host 127.0.0.1 --port 5106 --strictPort"
    $deadline = [DateTime]::UtcNow.AddSeconds(15)
    Wait-ServiceReady "$api/api/health"
    Wait-ServiceReady $web
    Write-Host "Open $web  |  API $api/docs"
    Wait-ServiceReady 'http://127.0.0.1:8108/api/health'
    Write-Host 'Sandbox http://127.0.0.1:8108 (loopback only)'
    if ($smoke) {
        $health = Invoke-RestMethod "$api/api/health"
        if (!$health.sandbox_reachable -or $health.challenges_loaded -ne 20) { throw 'Factory not ready' }
        $grid = Invoke-RestMethod "$api/api/challenges"
        $stats = Invoke-RestMethod "$api/api/stats/progress"
        if ($grid.items.Count -ne 20 -or $stats.total -ne 20) { throw 'Unexpected module count' }
        Set-Location $backend
        & $python -m app.cli verify-health
        Confirm-ExitCode
        & $python (Join-Path $PSScriptRoot 'solve.py') --all | Out-Null
        Confirm-ExitCode
        if ((Invoke-WebRequest -UseBasicParsing $web).Content -notmatch 'id=.root.') { throw 'Missing UI root' }
        Write-Host 'Smoke checks passed'
    } else {
        Write-Host 'Press Ctrl+C to stop.'
        while ($true) {
            Start-Sleep -Seconds 1
            foreach ($server in $servers) {
                if ($server.HasExited) { throw "Server exited with code $($server.ExitCode)" }
            }
        }
    }
} finally {
    Pop-Location
    Stop-PortListener -Ports $ports
}
