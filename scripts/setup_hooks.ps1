# Install git pre-push hook for AI log submission (Windows PowerShell).
# Run once after cloning: powershell -ExecutionPolicy Bypass -File scripts\setup_hooks.ps1

$ErrorActionPreference = 'Stop'

$HookFile = '.git/hooks/pre-push'

# Git on Windows runs hooks via Git Bash, so the hook body must be bash.
$HookBody = @'
#!/usr/bin/env bash
# Pre-push: sweep recent Antigravity / Gemini prompts, submit AI logs, then
# block direct pushes to main/develop (PR only, see scripts/guard_protected_push.sh).
# Uses the cross-platform Python launcher so it works whether the user
# has python3, python, or only the `py` launcher (Windows).
refs=$(cat)  # git passes the refs being pushed on stdin; read before anything else
bash scripts/_pyrun.sh scripts/log_antigravity.py --auto </dev/null || true
bash scripts/_pyrun.sh scripts/submit_log.py </dev/null || true
# tr -d '\r': still works if a Windows checkout turned the script into CRLF (clones made before .gitattributes)
echo "$refs" | bash -c "$(tr -d '\r' < scripts/guard_protected_push.sh)"  # AI log never blocks; only this check does
'@

# The hook must be LF + UTF-8 without BOM: a CRLF checkout of this .ps1 puts CRLF into the
# here-string, and Set-Content -Encoding UTF8 (PowerShell 5.1) writes a BOM before '#!' so Git cannot run the hook.
$HookBody = ($HookBody -replace "`r`n", "`n") + "`n"
[System.IO.File]::WriteAllText((Join-Path (Get-Location) $HookFile), $HookBody, (New-Object System.Text.UTF8Encoding $false))
Write-Host "[ai-log] Git pre-push hook installed."

if (-not (Test-Path .ai-log)) { New-Item -ItemType Directory -Path .ai-log | Out-Null }
if (-not (Test-Path .ai-log/.gitkeep)) { New-Item -ItemType File -Path .ai-log/.gitkeep | Out-Null }

Write-Host "[ai-log] Setup complete. Configure AI_LOG_SERVER in your .env file."
