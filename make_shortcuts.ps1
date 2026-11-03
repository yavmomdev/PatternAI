# Creates the PatternAI shortcuts (with the PatternAI icon). Run by setup.bat; safe to run again.
#   Desktop:     PatternAI
#   Start menu:  PatternAI\PatternAI  and  PatternAI\PatternAI Setup
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$exe  = Join-Path $root 'PatternAI.exe'   # built by setup.bat; falls back to PatternAI.bat
$icon = Join-Path $root 'assets\patternai.ico'
$ws   = New-Object -ComObject WScript.Shell

function New-Shortcut($dir, $name, $bat, $desc) {
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $lnk = $ws.CreateShortcut((Join-Path $dir "$name.lnk"))
    $target = Join-Path $root $bat
    if ($bat -eq 'PatternAI.bat' -and (Test-Path $exe)) { $target = $exe }
    $lnk.TargetPath       = $target
    $lnk.WorkingDirectory = $root
    $lnk.IconLocation     = "$icon,0"
    $lnk.Description      = $desc
    $lnk.Save()
    Write-Output "Created $($lnk.FullName)"
}

$desktop = [Environment]::GetFolderPath('Desktop')
$start   = Join-Path ([Environment]::GetFolderPath('Programs')) 'PatternAI'

New-Shortcut $desktop 'PatternAI'       'PatternAI.bat'  'Start the PatternAI card matcher'
New-Shortcut $start   'PatternAI'       'PatternAI.bat'  'Start the PatternAI card matcher'
New-Shortcut $start   'PatternAI Setup' 'setup.bat' 'Install or repair PatternAI'
