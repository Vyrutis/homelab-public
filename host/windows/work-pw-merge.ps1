# Merge browser password exports (Chrome/Edge/Firefox CSV) into one Bitwarden-format CSV
# with every entry in the folder WORK. Optionally adds saved Wi-Fi passwords.
# Usage:  powershell -ExecutionPolicy Bypass -File work-pw-merge.ps1 -InDir C:\work-pw-export [-Wifi]
param(
  [Parameter(Mandatory)][string]$InDir,
  [string]$Folder = 'WORK',
  [switch]$Wifi
)
$ErrorActionPreference = 'Stop'
$out = Join-Path $InDir 'bitwarden-import.csv'
$rows = New-Object System.Collections.Generic.List[object]

function Add-Row($name, $uri, $user, $pass, $note) {
  $rows.Add([pscustomobject]@{
    folder = $Folder; favorite = 0; type = 'login'; name = $name; notes = $note
    fields = ''; reprompt = 0; login_uri = $uri; login_username = $user
    login_password = $pass; login_totp = ''
  })
}

Get-ChildItem $InDir -Filter *.csv | Where-Object { $_.Name -ne 'bitwarden-import.csv' } | ForEach-Object {
  foreach ($r in Import-Csv $_.FullName) {
    $url = $r.url
    $name = if ($r.PSObject.Properties.Name -contains 'name' -and $r.name) { $r.name }
            elseif ($url) { ([uri]$url).Host } else { $_.BaseName }
    $note = if ($r.PSObject.Properties.Name -contains 'note') { $r.note } else { '' }
    Add-Row $name $url $r.username $r.password $note
  }
}

if ($Wifi) {
  $profiles = netsh wlan show profiles | Select-String 'All User Profile\s*:\s*(.+)$' |
    ForEach-Object { $_.Matches[0].Groups[1].Value.Trim() }
  foreach ($p in $profiles) {
    $k = netsh wlan show profile name="$p" key=clear | Select-String 'Key Content\s*:\s*(.+)$'
    if ($k) { Add-Row "Wi-Fi $p" '' $p $k.Matches[0].Groups[1].Value.Trim() 'Wi-Fi' }
  }
}

$rows | Export-Csv $out -NoTypeInformation -Encoding UTF8
"{0} entries written to {1} (folder {2})" -f $rows.Count, $out, $Folder
