#!/usr/bin/env python3
"""Scan Vue SFCs for performance and reuse leads. Prints JSON; changes nothing.

Usage: python scan_vue.py <file-or-dir> [...]

Every signal is a lead for a human or model to confirm by reading the code.
Regex scanning is deliberate: it needs no node_modules, and the leads only have to be good enough to point at the right lines.
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

INDEX_KEY = re.compile(r':key="\s*(index|idx|i|n)\s*"')
CONSOLE = re.compile(r"\bconsole\.(log|debug|info|table)\s*\(")
DEEP_WATCH = re.compile(r"\bdeep\s*:\s*true")
VFOR_VIF = re.compile(r"<[^>]*\bv-for=[^>]*\bv-if=|<[^>]*\bv-if=[^>]*\bv-for=")
TEMPLATE_CALL = re.compile(r"(?:\{\{|=\")[^}\"]*?\b([a-zA-Z_]\w*)\s*\(")
FUNC_DEF = re.compile(
    r"^\s*(?:const|let)\s+([a-zA-Z_]\w*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[a-zA-Z_]\w*)\s*=>"
    r"|^\s*(?:async\s+)?function\s+([a-zA-Z_]\w*)\s*\("
    # Options API method shorthand: `formatNumber(value) {`
    r"|^\s*(?:async\s+)?([a-zA-Z_]\w*)\s*\([^)]*\)\s*\{"
)
NOT_METHODS = {"if", "for", "while", "switch", "catch", "function", "return", "setup", "data", "mounted", "created", "onMounted"}
EXPORT = re.compile(r"^export\s+(?:async\s+)?(?:function|const)\s+([a-zA-Z_]\w*)")
# Calls that are template built-ins or i18n, not component work worth flagging.
IGNORED_CALLS = {"t", "$t", "String", "Number", "Math", "Object", "Array", "JSON", "Date", "parseInt", "parseFloat"}


def blocks(text):
    """Return (template_start_line, template_text, script_start_line, script_text)."""
    def grab(tag):
        m = re.search(rf"<{tag}\b[^>]*>(.*)</{tag}>", text, re.S)
        if not m:
            return 0, ""
        return text[: m.start(1)].count("\n") + 1, m.group(1)

    t_start, template = grab("template")
    s_start, script = grab("script")
    return t_start, template, s_start, script


def line_hits(body, start, pattern, group=0):
    hits = []
    for offset, line in enumerate(body.splitlines()):
        for m in pattern.finditer(line):
            hits.append({"line": start + offset, "match": m.group(group).strip()[:120]})
    return hits


def scan_file(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    t_start, template, s_start, script = blocks(text)
    defined = {}
    for offset, line in enumerate(script.splitlines()):
        m = FUNC_DEF.match(line)
        if m:
            name = m.group(1) or m.group(2) or m.group(3)
            if name not in NOT_METHODS:
                defined[name] = s_start + offset
    calls = defaultdict(list)
    for offset, line in enumerate(template.splitlines()):
        for m in TEMPLATE_CALL.finditer(line):
            name = m.group(1)
            if name not in IGNORED_CALLS:
                calls[name].append(t_start + offset)
    return {
        "file": str(path),
        "lines": text.count("\n") + 1,
        "index_keys": line_hits(template, t_start, INDEX_KEY),
        "console_calls": line_hits(script, s_start, CONSOLE),
        "deep_watchers": line_hits(script, s_start, DEEP_WATCH),
        "v_for_with_v_if": line_hits(template, t_start, VFOR_VIF),
        # Only functions defined in this file: those are the ones that may hide real work.
        "template_function_calls": {n: lines for n, lines in calls.items() if n in defined},
        "functions_defined": defined,
    }


def find_src_root(paths):
    for p in paths:
        for parent in [p, *p.parents]:
            if (parent / "utils").is_dir() or (parent / "composables").is_dir():
                return parent
    return None


def shared_helpers(src_root):
    found = {}
    if not src_root:
        return found
    for sub in ("utils", "composables"):
        for f in sorted((src_root / sub).glob("*.[jt]s")) if (src_root / sub).is_dir() else []:
            names = [m.group(1) for line in f.read_text(encoding="utf-8").splitlines() if (m := EXPORT.match(line))]
            if names:
                found[str(f)] = names
    return found


def main(args):
    if not args:
        sys.exit(__doc__)
    paths = [Path(a).resolve() for a in args]
    files = sorted({f for p in paths for f in ([p] if p.is_file() else p.rglob("*.vue")) if "node_modules" not in f.parts})
    results = [scan_file(f) for f in files]
    owners = defaultdict(list)
    for r in results:
        for name, line in r["functions_defined"].items():
            owners[name].append(f'{r["file"]}:{line}')
    duplicates = {n: locs for n, locs in sorted(owners.items()) if len(locs) > 1}
    helpers = shared_helpers(find_src_root(paths))
    exported = {name for names in helpers.values() for name in names}
    for r in results:
        del r["functions_defined"]
    print(json.dumps({
        "files": results,
        "duplicates": duplicates,
        # Local functions named like a shared export: likely a copy that should import the shared one.
        "shadows_shared_helper": {n: owners[n] for n in sorted(exported) if n in owners},
        "shared_helpers": helpers,
    }, indent=2))


if __name__ == "__main__":
    main(sys.argv[1:])
