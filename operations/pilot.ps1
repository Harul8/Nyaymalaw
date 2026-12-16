# The pilot at https://nyaymalaw.in. Windows' task "NM pilot server" starts this at sign-in, and the
# "NM pilot tunnel" task brings visitors to it. Answers are scripted.
# To bring newer code to the website, stop the first task and start it again. To see what NM says, run this file by hand.
$root = Split-Path -Parent $PSScriptRoot
$data = Join-Path $env:USERPROFILE "NM-website-data"
$start = New-Object System.Diagnostics.ProcessStartInfo
$start.FileName = "$root\.venv\Scripts\python.exe"
Push-Location -LiteralPath $root
try {
    & $start.FileName -m nm.installation --data $data --import-owner (Join-Path $root ".nm\pilot\advocates")
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
}
$start.Arguments = "-m standins.start --port 8000 --address https://nyaymalaw.in --data `"$data`" --stop-when-input-closes --real-sign-in"
$start.WorkingDirectory = $root
$start.UseShellExecute = $false
$start.RedirectStandardInput = $true   # it closes when this ends, however it ends, and NM then stops in an orderly way
while ($true) {
    [System.Diagnostics.Process]::Start($start).WaitForExit()
    Start-Sleep 10
}
