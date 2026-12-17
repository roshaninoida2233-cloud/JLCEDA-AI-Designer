#!/usr/bin/env python3
"""Read the official EasyEDA / JLCEDA Pro CLI guide safely. Never execute downloaded text.

Examples:
  python3 scripts/guide.py                   # Print full guide (backward-compatible)
  python3 scripts/guide.py --toc             # List section headings with line numbers
  python3 scripts/guide.py --section 1-7     # Read sections 1 through 7
  python3 scripts/guide.py --section 8.12    # Read section 8.12 (and its subsections)
  python3 scripts/guide.py --search Persist  # Search lines with context
"""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys
import tempfile
import time
from urllib.request import urlopen

GUIDE_URL = "https://prodocs.lceda.cn/storage/texts/api/guide/cli-for-ai.md"
CACHE_PATH = Path(tempfile.gettempdir()) / "jlceda_cli_for_ai_guide.md"
CACHE_TTL_SECONDS = 6 * 3600
HEADING_RE = re.compile(r"^(#{1,4})\s+(.*)$")
NUM_PREFIX_RE = re.compile(r"^(\d+(?:\.\d+)*)\b")


def validate_guide(text: str) -> str:
    if not text.startswith("# ") or "waitForPersistReady" not in text:
        raise SystemExit("Unexpected guide format. Verify the official URL.")
    return text


def load_guide(refresh: bool = False, timeout: int = 30) -> str:
    if not refresh and CACHE_PATH.is_file():
        age = time.time() - CACHE_PATH.stat().st_mtime
        if 0 <= age <= CACHE_TTL_SECONDS:
            cached = CACHE_PATH.read_text(encoding="utf-8")
            if cached.startswith("# ") and "waitForPersistReady" in cached:
                return cached

    with urlopen(GUIDE_URL, timeout=timeout) as response:
        text = response.read().decode("utf-8-sig").replace("\r\n", "\n")
    validate_guide(text)
    try:
        tmp_path = CACHE_PATH.with_suffix(".tmp")
        tmp_path.write_text(text, encoding="utf-8")
        tmp_path.replace(CACHE_PATH)
    except OSError:
        pass
    return text


def parse_sections(lines: list[str]) -> list[dict]:
    """Parse markdown headings outside fenced code blocks."""
    sections: list[dict] = []
    in_fence = False
    for idx, line in enumerate(lines):
        stripped = line.lstrip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        m = HEADING_RE.match(line)
        if not m:
            continue
        level = len(m.group(1))
        title = m.group(2).strip()
        num_match = NUM_PREFIX_RE.match(title)
        num_tuple = (
            tuple(int(p) for p in num_match.group(1).split("."))
            if num_match
            else None
        )
        sections.append(
            {
                "level": level,
                "title": title,
                "num": num_tuple,
                "num_str": num_match.group(1) if num_match else "",
                "start": idx,
            }
        )

    for i, sec in enumerate(sections):
        end = len(lines)
        for nxt in sections[i + 1 :]:
            if nxt["level"] <= sec["level"]:
                end = nxt["start"]
                break
        sec["end"] = end
    return sections


def parse_num_tuple(raw: str) -> tuple[int, ...] | None:
    raw = raw.strip()
    if re.fullmatch(r"\d+(?:\.\d+)*", raw):
        return tuple(int(x) for x in raw.split("."))
    return None


def num_in_range(
    num: tuple[int, ...] | None,
    lo: tuple[int, ...],
    hi: tuple[int, ...],
) -> bool:
    if num is None:
        return False
    # Prefix-aware range check: e.g. 1-7 matches (1,) .. (7, 5), 8.1-8.6 matches (8,1) .. (8,6,...)
    lo_cmp = num[: len(lo)]
    hi_cmp = num[: len(hi)]
    return lo <= lo_cmp and hi_cmp <= hi


def select_lines_for_spec(lines: list[str], sections: list[dict], spec: str) -> str:
    chosen = [False] * len(lines)
    # Always include preamble before first ## when section 1 is requested
    first_h2 = next((s["start"] for s in sections if s["level"] == 2), 0)

    for token in [t.strip() for t in spec.split(",") if t.strip()]:
        if "-" in token:
            left, right = token.split("-", 1)
            lo, hi = parse_num_tuple(left), parse_num_tuple(right)
            if lo is not None and hi is not None:
                if lo <= (1,) <= hi:
                    for i in range(0, first_h2):
                        chosen[i] = True
                for s in sections:
                    if num_in_range(s["num"], lo, hi):
                        for i in range(s["start"], s["end"]):
                            chosen[i] = True
                continue

        exact_num = parse_num_tuple(token)
        if exact_num is not None:
            if exact_num == (1,):
                for i in range(0, first_h2):
                    chosen[i] = True
            for s in sections:
                if s["num"] is not None and s["num"][: len(exact_num)] == exact_num:
                    for i in range(s["start"], s["end"]):
                        chosen[i] = True
            continue

        kw = token.lower()
        for s in sections:
            if kw in s["title"].lower():
                for i in range(s["start"], s["end"]):
                    chosen[i] = True

    selected = [lines[i] for i, flag in enumerate(chosen) if flag]
    if not selected:
        raise SystemExit(f"No section matched '{spec}'. Run with --toc to inspect headings.")
    return "\n".join(selected) + "\n"


def format_toc(sections: list[dict]) -> str:
    out = []
    for s in sections:
        indent = "  " * max(0, s["level"] - 1)
        out.append(f"{indent}{'#' * s['level']} {s['title']}  (L{s['start'] + 1}-L{s['end']})")
    return "\n".join(out) + "\n"


def search_guide(lines: list[str], query: str, context: int = 2) -> str:
    q = query.lower()
    hits = [i for i, line in enumerate(lines) if q in line.lower()]
    if not hits:
        raise SystemExit(f"No matches found for '{query}'.")
    shown: list[str] = []
    last_end = -1
    for h in hits:
        start = max(0, h - context)
        end = min(len(lines), h + context + 1)
        if last_end != -1 and start > last_end:
            shown.append("---")
        for idx in range(max(start, last_end), end):
            shown.append(f"L{idx + 1}: {lines[idx]}")
        last_end = max(last_end, end)
    return "\n".join(shown) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Fetch and read the official JLCEDA / EasyEDA Pro CLI guide by section."
    )
    parser.add_argument("--toc", action="store_true", help="Print table of contents with line ranges")
    parser.add_argument(
        "--section",
        help="Section number, range, comma-list, or title keyword (e.g. '1-7', '8.12', '9-10', 'Source APIs')",
    )
    parser.add_argument("--search", help="Case-insensitive keyword search with context")
    parser.add_argument("--context", type=int, default=2, help="Context lines for --search (default: 2)")
    parser.add_argument("--refresh", action="store_true", help="Bypass local cache and re-download")
    args = parser.parse_args()

    text = load_guide(refresh=args.refresh)
    lines = text.splitlines()
    sections = parse_sections(lines)

    if args.toc:
        output = format_toc(sections)
    elif args.section:
        output = select_lines_for_spec(lines, sections, args.section)
    elif args.search:
        output = search_guide(lines, args.search, context=max(0, args.context))
    else:
        output = text if text.endswith("\n") else text + "\n"

    sys.stdout.buffer.write(output.encode("utf-8"))


if __name__ == "__main__":
    main()
