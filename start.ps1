param([switch]$NoBrowser, [switch]$NoHotkeys)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$python = Join-Path $root '.venv/Scripts/python.exe'
$runner = Join-Path $root 'run-copilot.py'
$log = Join-Path $root 'results/app.log'
if (!(Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Create the .venv environment first. See README.md.' }
if (!(Test-Path -LiteralPath (Join-Path $root 'upstream/copilot/__main__.py') -PathType Leaf)) { throw 'Set up the upstream checkout first. See README.md.' }
foreach ($folder in 'results', 'work') {
    New-Item -ItemType Directory -Path (Join-Path $root $folder) -Force | Out-Null
}
$runArgs = @('--log', $log)
if ($NoHotkeys) { $runArgs += '--no-hotkeys' }
if ($NoBrowser) { $runArgs += '--no-browser' }
$env:PYTHONUTF8 = '1'
& $python $runner @runArgs
exit $LASTEXITCODE
