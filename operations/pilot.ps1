# NM on its public address, https://nyaymalaw.in (DR-028). Windows' task "NM pilot server" starts this at sign-in, and the task "NM pilot tunnel"
# brings visitors to it. What it runs, and how another version is put there, is in tools\website.py.
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
& "$root\.venv\Scripts\python.exe" "$root\tools\website.py" run --as-long-as $PID
