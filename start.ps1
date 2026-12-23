$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host "Starting Company Brain (SkillForge) at http://127.0.0.1:8765 ..." -ForegroundColor Cyan
Start-Process "http://127.0.0.1:8765" | Out-Null
python (Join-Path $ScriptDir "backend\server.py")
