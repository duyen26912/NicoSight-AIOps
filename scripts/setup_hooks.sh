#!/usr/bin/env bash
# Install git pre-push hook for AI log submission (POSIX / Git Bash).
# Run once after cloning: bash scripts/setup_hooks.sh
set -e

HOOK_FILE=".git/hooks/pre-push"

cat > "$HOOK_FILE" <<'EOF'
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
EOF

chmod +x "$HOOK_FILE"
chmod +x scripts/_pyrun.sh scripts/guard_protected_push.sh 2>/dev/null || true
echo "[ai-log] Git pre-push hook installed (AI log + chặn push thẳng main/develop)."

mkdir -p .ai-log
touch .ai-log/.gitkeep

echo "[ai-log] Setup complete. Configure AI_LOG_SERVER in your .env file."
