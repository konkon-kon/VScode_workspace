---
name: file-study-url
description: Use when the user asks to review, rate, or file new URLs in 285_z   URL_Reference_Catalog.md or clean up checked Inbox items.
---

# File Study URL (`285`)

Follow this runbook whenever reviewing or updating `Obsidian Notes AI Agent project/285_z   URL_Reference_Catalog.md`:

## Steps

1. **Check for Synology Drive conflicts first:**
   - Look for any `*Conflict*` files inside `Obsidian Notes AI Agent project/` before editing. Never delete, overwrite, or auto-merge conflict copies—stop and report them to the user.
2. **Re-read the catalog in full:**
   - Read `Obsidian Notes AI Agent project/285_z   URL_Reference_Catalog.md` immediately before editing so you don't overwrite changes made in Obsidian.
3. **Clean up reviewed Inbox items:**
   - Inside `## Inbox for New Unsorted URLs`, delete any lines already checked off (`- [x]`).
4. **Evaluate each new unsorted URL:**
   - Look up the URL via web search (or read its saved copy in `200 Antigravity Files/285/references and samples/` if present).
   - Strip tracking query parameters (`?utm_*`, etc.).
   - Rate **`5/5`** (essential primary source / best for NotebookLM), **`4/5`** (strong practical tutorial/case study), **`3/5`** (narrow Q&A or `*(Index)*` portal), **`2/5`** (broad homepage / newer-version article), or **`1/5`** (broken/superseded/temporary download link).
   - Pick **one primary section** (`00`–`07`) in `285_z   URL_Reference_Catalog.md`.
5. **File in both places (preserve UTF-8, edit in place):**
   - Add the formatted table row to `285_z   URL_Reference_Catalog.md`, update the total evaluated link count in the top tip callout, and bump `updated:` in YAML frontmatter.
   - Re-read the matching subject note (`285   01`–`07_*.md`), add the entry to its grouped `> [!info]- Linked Sources` box, and bump its `updated:` date.
6. **Leave an unchecked review memo in the Inbox:**
   - Replace the raw pasted URL in `## Inbox for New Unsorted URLs` with:
     `- [ ] <clean-url> — **Moved to:** Section <NN> below & [[285   <Note>]] *(check when reviewed so AI can delete)*`
7. **Report concisely:**
   - State the article title, rating, target section, and link both updated `.md` files with clickable `file:///` links.
