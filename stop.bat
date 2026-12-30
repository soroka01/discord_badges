@echo off
setlocal EnableExtensions
cd /d "%~dp0"
chcp 65001 >nul 2>&1
title Stop Discord Games

rem Stops only the copy started from THIS folder: discord_games.py, its start.bat window and the stand-ins in play\.
rem Stand-ins also exit by themselves within a second after the script dies. The journal is saved after every batch.
set "STOP_PS=$dir = (Get-Location).Path + '\'; $cmp = [StringComparison]::OrdinalIgnoreCase; $all = @(Get-CimInstance Win32_Process); $ids = @(); foreach ($p in @($all | Where-Object { $_.Name -match '^python' -and $_.CommandLine -match 'discord_games[.]py' })) { $up = $all | Where-Object { $_.ProcessId -eq $p.ParentProcessId } | Select-Object -First 1; $own = ($p.ExecutablePath -and $p.ExecutablePath.StartsWith($dir, $cmp)) -or ($up -and $up.ExecutablePath -and $up.ExecutablePath.StartsWith($dir, $cmp)); if (-not $own) { continue }; $ids += [int]$p.ProcessId; if ($up -and $up.Name -eq 'cmd.exe' -and $up.CommandLine -match 'start[.]bat') { $ids += [int]$up.ProcessId } }; $play = $dir + 'play\'; foreach ($s in @($all | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($play, $cmp) })) { $ids += [int]$s.ProcessId }; if ($ids.Count -eq 0) { 'Discord Games is not running.' } else { $ids | Sort-Object -Unique | ForEach-Object { Stop-Process -Id $_ -Force -ErrorAction SilentlyContinue }; Start-Sleep -Seconds 1; 'Discord Games stopped.' }; Remove-Item -LiteralPath 'play' -Recurse -Force -ErrorAction SilentlyContinue; exit 0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "%STOP_PS%"
set "EXIT_CODE=%ERRORLEVEL%"
timeout /t 3 /nobreak >nul 2>&1
endlocal & exit /b %EXIT_CODE%
