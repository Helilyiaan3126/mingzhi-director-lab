@echo off
setlocal
pushd "%~dp0"
if errorlevel 1 exit /b 1
set "PYTHONPATH=%CD%\src;%PYTHONPATH%"
powershell.exe -NoProfile -Command "$apiHost=if($env:MZ_HOST){$env:MZ_HOST}else{'127.0.0.1'}; $apiPort=if($env:MZ_PORT){[int]$env:MZ_PORT}else{8194}; $url=('http://'+$apiHost+':'+$apiPort); function IsReady { try { $result=Invoke-RestMethod -Uri ($url+'/api/health') -TimeoutSec 1; return ($result.status -eq 'ok' -and $result.fts5 -eq $true -and $result.port -eq $apiPort) } catch { return $false } }; if (-not (IsReady)) { $client=New-Object Net.Sockets.TcpClient; try { $busy=$client.ConnectAsync($apiHost,$apiPort).Wait(300) -and $client.Connected } catch { $busy=$false } finally { $client.Dispose() }; if ($busy) { Write-Error ('Port '+$apiPort+' is occupied or the service is still starting.'); exit 1 }; $python=Join-Path (Get-Location).Path '.venv\Scripts\python.exe'; if ($env:MZ_PYTHON -and (Test-Path -LiteralPath $env:MZ_PYTHON -PathType Leaf)) { $python=$env:MZ_PYTHON } elseif (-not (Test-Path -LiteralPath $python -PathType Leaf)) { $cmd=Get-Command python -ErrorAction SilentlyContinue; if ($cmd) { $python=$cmd.Source } else { Write-Error ('Python not found: '+$python); exit 1 } }; $process=Start-Process -FilePath $python -ArgumentList '-m','mz.cli','serve' -WorkingDirectory (Get-Location).Path -WindowStyle Hidden -PassThru; $deadline=(Get-Date).AddSeconds(20); while (-not (IsReady)) { if ($process.HasExited -or (Get-Date) -ge $deadline) { Write-Error ('MZ API did not start on port '+$apiPort+'. Run 04_scripts\health-check.ps1 -Offline for diagnostics.'); exit 1 }; Start-Sleep -Milliseconds 250 } }; Start-Process -FilePath $url"
set "result=%ERRORLEVEL%"
popd
if not "%result%"=="0" pause
exit /b %result%
