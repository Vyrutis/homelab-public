# drop.ps1: Windows client for drop.lab (shared inbox on the NUC). Windows PowerShell 5.1, no admin needed.
#   .\drop.ps1 send FILE...        upload files           .\drop.ps1 text "hello"   send text or a link
#   .\drop.ps1 ls                  list items             .\drop.ps1 get ID [DIR]   download (text/link items are printed)
#   .\drop.ps1 rm ID               delete an item
# Token: $env:USERPROFILE\.drop-token (one line, see docs/drop.md). Server: $env:DROP_URL or https://drop.lab.
# "Send to" menu: .\drop.ps1 install-sendto   (adds "Drop" to Explorer > right-click > Send to)
param([Parameter(Position = 0)][string]$Cmd, [Parameter(Position = 1, ValueFromRemainingArguments = $true)][string[]]$Rest)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # the 5.1 progress bar makes big downloads extremely slow
$Url = if ($env:DROP_URL) { $env:DROP_URL.TrimEnd('/') } else { 'https://drop.lab' }
$TokenFile = Join-Path $env:USERPROFILE '.drop-token'
if (-not (Test-Path $TokenFile) -and $Cmd -ne 'install-sendto') { throw "no token: put it in $TokenFile" }
$Token = if (Test-Path $TokenFile) { (Get-Content $TokenFile -Raw).Trim() } else { '' }
$Auth = @{ Authorization = "Bearer $Token"; 'X-Drop' = '1' }

function Send-Drop([string]$Path) {
  $f = Get-Item -LiteralPath $Path
  if ($f.PSIsContainer) { Write-Warning "skip $($f.Name): folder (zip it first)"; return }
  # HttpClient streams the file; Invoke-RestMethod would load it into memory.
  Add-Type -AssemblyName System.Net.Http
  $h = New-Object System.Net.Http.HttpClientHandler
  $c = New-Object System.Net.Http.HttpClient($h)
  $c.Timeout = [TimeSpan]::FromHours(2)
  $fs = [System.IO.File]::OpenRead($f.FullName)
  try {
    $req = New-Object System.Net.Http.HttpRequestMessage([System.Net.Http.HttpMethod]::Post, "$Url/api/file")
    $req.Headers.Add('Authorization', "Bearer $Token")
    $req.Headers.Add('X-Drop', '1')
    $req.Headers.Add('X-Filename', [Uri]::EscapeDataString($f.Name))
    $req.Content = New-Object System.Net.Http.StreamContent($fs)
    $req.Content.Headers.ContentType = New-Object System.Net.Http.Headers.MediaTypeHeaderValue('application/octet-stream')
    $res = $c.SendAsync($req).GetAwaiter().GetResult()
    $body = $res.Content.ReadAsStringAsync().GetAwaiter().GetResult()
    if (-not $res.IsSuccessStatusCode) { throw "error $([int]$res.StatusCode): $body" }
    $it = $body | ConvertFrom-Json
    "sent {0} ({1:N1} MB) id {2}" -f $it.name, ($f.Length / 1MB), $it.id
  } finally { $fs.Dispose(); $c.Dispose() }
}

function Get-Items { (Invoke-RestMethod -Headers $Auth -Uri "$Url/api/items?since=-1").items }

switch ($Cmd) {
  'send' { if (-not $Rest) { throw 'usage: drop.ps1 send FILE...' }; foreach ($p in $Rest) { Send-Drop $p } }
  'text' {
    $t = $Rest -join ' '
    if (-not $t.Trim()) { throw 'usage: drop.ps1 text "..."' }
    $body = [System.Text.Encoding]::UTF8.GetBytes((@{ text = $t } | ConvertTo-Json -Compress))
    $it = Invoke-RestMethod -Method Post -Headers $Auth -Uri "$Url/api/text" -ContentType 'application/json' -Body $body
    "sent $($it.kind) id $($it.id)"
  }
  'ls' {
    Get-Items | ForEach-Object {
      $what = if ($_.kind -eq 'file') { $_.name } else { $_.text -replace '\s+', ' ' }
      '{0}  {1:MM-dd HH:mm}  {2,-10} {3,-4} {4}' -f $_.id, ([DateTimeOffset]::FromUnixTimeSeconds([long]$_.created).LocalDateTime), $_.device, $_.kind, $what
    }
  }
  'get' {
    if (-not $Rest) { throw 'usage: drop.ps1 get ID [DIR]' }
    $it = Get-Items | Where-Object { $_.id -eq $Rest[0] }
    if (-not $it) { throw 'no such item' }
    if ($it.kind -ne 'file') { $it.text; break }
    $dir = if ($Rest.Count -gt 1) { $Rest[1] } else { '.' }
    $out = Join-Path $dir ([IO.Path]::GetFileName($it.name))
    if (Test-Path -LiteralPath $out) { $out = Join-Path $dir ("{0}-{1}{2}" -f [IO.Path]::GetFileNameWithoutExtension($it.name), $it.id.Substring(0, 4), [IO.Path]::GetExtension($it.name)) }
    $part = Join-Path $dir (".drop-$($it.id).part")      # no brackets in the temp name: -OutFile treats [ ] as wildcards
    try { Invoke-WebRequest -Headers $Auth -Uri "$Url/api/file/$($it.id)" -OutFile $part -UseBasicParsing; Move-Item -LiteralPath $part -Destination $out }
    finally { if (Test-Path -LiteralPath $part) { Remove-Item -LiteralPath $part -Force } }
    "saved $out"
  }
  'rm' {
    if (-not $Rest) { throw 'usage: drop.ps1 rm ID' }
    Invoke-RestMethod -Method Delete -Headers $Auth -Uri "$Url/api/items/$($Rest[0])" | Out-Null
    'deleted'
  }
  'install-sendto' {
    $lnk = Join-Path ([Environment]::GetFolderPath('SendTo')) 'Drop.lnk'
    $sh = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
    $sh.TargetPath = (Get-Command powershell.exe).Source
    $sh.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Minimized -File `"$PSCommandPath`" send"   # Explorer appends the selected file paths
    $sh.Save()
    "added $lnk"
  }
  default { Get-Content $PSCommandPath -TotalCount 6 | ForEach-Object { $_ -replace '^# ?', '' } }
}
