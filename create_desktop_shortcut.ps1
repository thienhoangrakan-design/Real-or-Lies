$ErrorActionPreference = "Stop"

$desktop = [Environment]::GetFolderPath("Desktop")
if (-not $desktop) {
    $desktop = Join-Path $env:USERPROFILE "Desktop"
}

$projectRoot = "C:\Users\ASUS\.gemini\antigravity\scratch\real-or-lies-cards"
$targetExe = Join-Path $projectRoot "release\RealOrLies_Portable\RealOrLies.exe"
$iconPath = Join-Path $projectRoot "assets\real_or_lies.ico"
$shortcutPath = Join-Path $desktop "Real or Lies.lnk"

$wsh = New-Object -ComObject WScript.Shell
$shortcut = $wsh.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $targetExe
$shortcut.WorkingDirectory = Split-Path -Parent $targetExe
$shortcut.IconLocation = "$iconPath,0"
$shortcut.Description = "Real or Lies - Poker & Blackjack 2D (Offline & Multiplayer)"
$shortcut.Save()

Write-Output "Created Desktop shortcut: $shortcutPath -> $targetExe"
