# The local app as it is, on its public address, https://nyaymalaw.in (DR-029). Windows' task "NM pilot server" starts this at sign-in, and the
# task "NM pilot tunnel", which is Cloudflare's program, brings visitors to it. Beyond the local app it has only its address and its own store.
# To bring newer code to the website, stop the first task and start it again. To see what NM says, run this file by hand.
$root = Split-Path -Parent $PSScriptRoot
$start = New-Object System.Diagnostics.ProcessStartInfo
$start.FileName = "$root\.venv\Scripts\python.exe"
$start.Arguments = "-m standins.start --port 8000 --address https://nyaymalaw.in --data `"$env:USERPROFILE\NM-website-data`" --stop-when-input-closes"
$start.WorkingDirectory = $root
$start.UseShellExecute = $false
$start.RedirectStandardInput = $true   # it closes when this ends, however it ends, and NM then stops in an orderly way
while ($true) {
    [System.Diagnostics.Process]::Start($start).WaitForExit()
    Start-Sleep 10
}
