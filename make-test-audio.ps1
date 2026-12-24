param([ValidateSet('en','zh')][string]$Language = 'en')
$ErrorActionPreference = 'Stop'
$voice = New-Object -ComObject SAPI.SpVoice
$voiceName = if ($Language -eq 'zh') { '*Huihui*' } else { '*Zira*' }
$selectedVoice = $voice.GetVoices() |
    Where-Object { $_.GetDescription() -like $voiceName } |
    Select-Object -First 1
if (-not $selectedVoice) { throw "A Windows voice matching $voiceName is required." }
$voice.Voice = $selectedVoice
$voice.Rate = 0
$voice.Volume = 85
$audioFolder = Join-Path $PSScriptRoot 'test-audio'
if ($Language -eq 'en') { $audioFolder = Join-Path $audioFolder 'english' }
$questions = Get-Content -LiteralPath (Join-Path $audioFolder 'questions.json') -Raw | ConvertFrom-Json
foreach ($question in $questions) {
    $path = Join-Path $audioFolder ($question.id + '.wav')
    $stream = New-Object -ComObject SAPI.SpFileStream
    $stream.Format.Type = 22
    $stream.Open($path, 3, $false)
    try {
        $voice.AudioOutputStream = $stream
        [void]$voice.Speak($question.text, 0)
    } finally {
        $stream.Close()
    }
}
