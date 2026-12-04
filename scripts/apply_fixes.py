"""
Apply a batch of translation fixes to a chapter file in one call.

Called by the Claude Code agent `hpmor-reviewer` (.claude/agents/hpmor-reviewer.md),
which bundles all fixes of a chapter into one call to save tool calls (tokens).

Usage: python3 scripts/apply_fixes.py chapters/hpmor-chapter-050.tex < fixes.json
fixes.json: [{"old": "exact text", "new": "replacement"}, ...]

Each "old" must occur exactly once, only in non-comment (not %) lines.
Valid fixes are applied, invalid ones are reported for retry.
"""

import fcntl
import json
import sys
from pathlib import Path


def apply_fixes(text: str, fixes: list[dict]) -> tuple[str, list[str]]:
    """Apply fixes to text, return new text and list of error messages."""
    errors = []
    for fix in fixes:
        old, new = fix["old"], fix["new"]
        lines = text.split("\n")
        hits = [i for i, ln in enumerate(lines) if old in ln]
        count = text.count(old)
        if count != 1 or len(hits) != 1:
            errors.append(f"{count}x found (need 1): {old!r}")
            continue
        if lines[hits[0]].lstrip().startswith("%"):
            errors.append(f"in % comment line, skipped: {old!r}")
            continue
        if "\n" in new:
            errors.append(f"newline in replacement, skipped: {old!r}")
            continue
        text = text.replace(old, new)
    return text, errors


def _selftest() -> None:
    t = "% EN als next\nDE als nächstes und so\nDE als nächstes"
    out, err = apply_fixes(
        t,
        [
            {"old": "nächstes und", "new": "Nächstes und"},
            {"old": "als nächstes", "new": "X"},  # still 1x after first fix
            {"old": "EN als", "new": "X"},  # comment line
            {"old": "missing", "new": "X"},
        ],
    )
    assert out == "% EN als next\nDE als Nächstes und so\nDE X", out
    assert len(err) == 2, err  # noqa: PLR2004


if __name__ == "__main__":
    _selftest()
    fixes = json.loads(sys.stdin.read())
    # lock: two agents may fix line ranges of the same chapter in parallel
    with Path(sys.argv[1]).open("r+", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        text, errors = apply_fixes(f.read(), fixes)
        f.seek(0)
        f.write(text)
        f.truncate()
    for e in errors:
        print("FAIL", e)
    print(f"done, {len(errors)} failed")
