---
name: vue-component-audit
description: Analyze Vue 3 component structure in this repo and apply optimizations for rendering performance and code reuse - unstable v-for keys, functions or logging re-run on every render, missing computed caching, oversized components, and helpers or markup duplicated across components that should share a composable, util or child component. Use this whenever the user asks to optimize, audit, clean up, speed up, de-duplicate, refactor or review .vue files, components, views or the frontend in general, even if they don't say "audit" (e.g. "Reports page feels slow", "there's a lot of copy-paste in the modals", "tidy up Dashboard.vue").
---

# Vue component audit

Find what makes this app's Vue components slow to render or repetitive to maintain, fix it, and prove the app still builds. The user chose fix-in-place over report-only, so the deliverable is a working change plus a short account of it, not a list of suggestions.

## Why the order below matters

Static scanning is cheap and exact for some problems (an index key is an index key) and blind to others (whether two functions are really the same). So scan first to get facts, then read the flagged code to judge, then change only what you have confirmed. Changing on the scanner's word alone produces wrong "fixes"; reading every file without the scanner wastes time and misses cross-file duplication.

## Workflow

1. **Scope.** Use the files or area the user named. If they said "the frontend" or nothing specific, take `client/src/views/` and `client/src/components/`.

2. **Scan.** Run the bundled scanner on the scope:
   ```bash
   uv run --no-project python .claude/skills/vue-component-audit/scripts/scan_vue.py <file-or-dir> [...]
   ```
   (Plain `python` works too where it is on PATH; the script only uses the standard library.) It prints JSON: per-file size and signals (index keys, debug `console.*`, `deep` watchers, `v-if` with `v-for`, component functions called from the template), plus `duplicates` (function names defined in more than one file), `shadows_shared_helper` (local functions named like an existing shared export) and `shared_helpers` (what `src/utils` and `src/composables` already export). Treat each signal as a lead to check, not a verdict.

3. **Judge.** Read `references/checklist.md` and the code behind each lead. Confirm a finding only when you can say what goes wrong (extra renders, a broken key on reorder, two copies that have drifted) and that the fix keeps behavior identical. Drop leads that turn out fine, for example a template function that is trivially cheap and not called in a loop, or an index key on a static list that never reorders. Note them briefly so the user sees they were considered.

4. **Rank.** Order confirmed findings by user impact: correctness risks first (unstable keys on lists that change, divergent duplicate helpers), then real render cost (work in hot template paths or large lists), then reuse and size. Fix in that order, and stop to ask before anything that changes visible behavior or public component props.

5. **Fix.** Prefer what already exists: a helper in `src/utils` or `src/composables` beats a new one, and a new shared helper beats a copy. Keep the codebase's patterns (see checklist "Project conventions"). How to make the edit:
   - **Small, mechanical edits** (swap a key to a stable field, delete debug logging, replace a local helper with an import of an identical shared one): edit directly.
   - **Significant `.vue` changes** (extracting a child component or composable, restructuring a component's script or template): this repo's CLAUDE.md requires delegating to the `vue-expert` agent. Give it the file, the confirmed finding, the exact target shape and the constraint "behavior and visible output must not change". If no agent tool is available in your environment, make the edit yourself with the same care and say so.
   - Add a one-line comment only where the reason for the change is not obvious from the code (per CLAUDE.md).

6. **Verify.** Run the client build (`cd client && npm run build`) and fix anything it reports. If a shared helper replaced local copies, check every call site still passes arguments the helper accepts. If you cannot run the build, say so plainly in the report rather than implying success.

7. **Report.** Use the format below. Keep it short; the diff is the detail.

## Report format

```markdown
## Vue component audit: <scope>

**Fixed** (most important first)
1. <file:line> - <what was wrong, in one line> -> <what changed>. Why it matters: <render cost / bug risk / duplication removed>.
2. ...

**Not changed**
- <file:line> - <lead that turned out fine, or a fix that needs the user's call, and why>

**Verification**: <build result; anything not checked>
```

## Scope guardrails

- Don't change behavior, styling or text, and don't add dependencies or new libraries. The value here is faster and leaner code that does exactly what it did.
- Don't rewrite Options API components to `<script setup>` or vice versa just for consistency; that is churn, not optimization.
- Leave pre-existing bugs that aren't performance or reuse issues alone; list them under "Not changed" so they aren't lost.
