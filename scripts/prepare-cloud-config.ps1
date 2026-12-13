[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z]:\\$')][string]$CardRoot,
    [string]$BotId = '7647087216547694086'
)

$ErrorActionPreference = 'Stop'
if ($BotId -notmatch '^[0-9]{1,32}$') { throw 'Invalid Agent bot ID.' }
if ($CardRoot) {
    $volume = [IO.DriveInfo]::new($CardRoot)
    if (!$volume.IsReady -or $volume.DriveType -ne 'Removable' -or
        $volume.DriveFormat -notin @('FAT', 'FAT32') -or
        !(Test-Path -LiteralPath (Join-Path $CardRoot 'VOICE\INDEX.JSN') -PathType Leaf)) {
        throw 'Expected an explicitly selected removable FAT voice card. No configuration written.'
    }
    $base = $CardRoot
} else {
    $base = Join-Path $PSScriptRoot 'local\private-card'
}

$lines = foreach ($pair in @(@('asr_key','DOUBAO_ASR_API_KEY'), @('agent_key','DOUBAO_AGENT_API_KEY'),
                              @('tts_key','DOUBAO_TTS_API_KEY'))) {
    $value = [Environment]::GetEnvironmentVariable($pair[1], 'User')
    if (!$value -or $value -notmatch '^[!-~]{1,255}$') { throw "Missing or invalid CurrentUser variable: $($pair[1])" }
    '{0}={1}' -f $pair[0], $value
}
$text = (($lines + "bot_id=$BotId") -join "`n") + "`n"
$dir = [IO.Directory]::CreateDirectory((Join-Path $base 'CFG')).FullName
$file = Join-Path $dir 'CLOUD.INI'
if ([IO.File]::Exists($file) -and $CardRoot -and [IO.File]::ReadAllText($file) -cne $text) {
    throw 'The card already contains a different CFG\CLOUD.INI; no change made.'
}
if (![IO.File]::Exists($file) -or [IO.File]::ReadAllText($file) -cne $text) {
    [IO.File]::WriteAllText($file, $text, [Text.Encoding]::ASCII)
}
if ([IO.File]::ReadAllText($file) -cne $text) { throw 'Private configuration readback failed.' }
Write-Output "Private configuration ready: $file (values not displayed)"
