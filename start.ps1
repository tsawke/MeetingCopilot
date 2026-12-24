param([switch]$NoBrowser, [switch]$NoHotkeys)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = Join-Path $root '.venv/Scripts/python.exe'
$runner = Join-Path $root 'run-copilot.py'
$log = Join-Path $root 'results/app.log'
$runArgs = @('--log', $log)
if ($NoHotkeys) { $runArgs += '--no-hotkeys' }
if ($NoBrowser) { $runArgs += '--no-browser' }
$env:PYTHONUTF8 = '1'
& $python $runner @runArgs
exit $LASTEXITCODE
