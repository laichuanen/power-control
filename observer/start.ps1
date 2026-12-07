$ErrorActionPreference = 'Stop'
$observerRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ready = $false
try { $state = Invoke-RestMethod -Uri 'http://127.0.0.1:8765/health' -TimeoutSec 2; $ready = $state.read_only -eq $true -and $state.device -eq '192.168.1.127:1621' } catch {}
if (-not $ready) {
    $pythonPath = (Get-Command python.exe).Source
    $process = Start-Process -FilePath $pythonPath -ArgumentList ('"' + (Join-Path $observerRoot 'server.py') + '"') -WorkingDirectory $observerRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $observerRoot 'server.log') -RedirectStandardError (Join-Path $observerRoot 'server-error.log')
    for ($attempt = 0; $attempt -lt 20; $attempt++) {
        Start-Sleep -Milliseconds 250
        try { $state = Invoke-RestMethod -Uri 'http://127.0.0.1:8765/health' -TimeoutSec 1; if ($state.read_only -eq $true -and $state.device -eq '192.168.1.127:1621') { $ready = $true; break } } catch {}
        if ($process.HasExited) { break }
    }
}
if (-not $ready) { throw 'Observer did not start; check server-error.log or port 8765.' }
Start-Process 'http://127.0.0.1:8765/'
