---
name: safe-github-push
description: Use when the user asks to commit and push changes in VScode_workapace to their Private GitHub repository safely.
---

# Safe GitHub Push (`VScode_workapace`)

Follow this checklist every time before committing and pushing to `origin/main`:

## Steps

1. **Inspect `git status --short` for private files:**
   - Confirm ZERO private/excluded files appear as staged or untracked: no `.env`, `*.db`, `*.sqlite*`, `*.fmp12`, `Human dev note.txt`, `dev note.txt`, `Obsidian Notes AI Agent project/`, `**/references and samples/`, `StoreName_Code_Alias.txt`, `100 VScode Files/`, or live API keys/secrets.
   - If anything sensitive appears, **stop immediately** and warn the user before staging.
2. **Verify anonymous Git email:**
   - Run `git config user.email` and confirm it matches the `@users.noreply.github.com` address (never a personal email).
3. **Run tests for modified Python projects:**
   - If `200 Antigravity Files/211_D/Receipt_OCR_System/` changed: run `python -m pytest -q` there.
   - If `200 Antigravity Files/233/` changed: run `python -m pytest -q` there.
   - Do not push if any test fails.
4. **Stage and commit intended files only:**
   - Prefer explicit paths (or `git add -A` only after step 1 confirms a completely clean list).
   - Try `git commit -m "<clear message>"` inside the sandbox first; if Windows sandbox blocks `.git/index.lock` with `Permission denied`, rerun with `BypassSandbox: true`.
5. **Push to `origin/main`:**
   - Try `git push` inside the sandbox first; if DNS/network is blocked, rerun `git push` with `BypassSandbox: true`.
6. **Confirm completion:**
   - Report the short commit hash, branch (`main -> origin/main`), and summary of files pushed.
