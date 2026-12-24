#!/usr/bin/env python3
"""Prototype validator for the Operation Card format.

Checks the rules that a JSON Schema cannot express — cross-references between steps, tests and
interfaces — plus the structural rules, so that it can run the conformance corpus end to end; and,
first, the published JSON Schema itself, as the TypeScript twin does (1.4.3, json_schema.py).

This is a prototype, not a package: it exists to prove the format is implementable on a second
runtime and to keep the corpus honest before the reference implementation is written.

Usage:
    python validate.py --conformance          run the conformance corpus
    python validate.py <path> [<path> ...]    validate cards (files or directories)
    --no-schema                               skip the JSON Schema, keep the rules
"""
from __future__ import annotations

import argparse
import errno
import os
import re
import sys
import unicodedata

import json_schema
import yaml12

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
CORPUS = os.path.join(REPO, "tests", "conformance")

REQUIRED = ["id", "title", "actors", "maturity", "steps",
            "concurrency", "interfaces", "data", "provenance", "reversibility"]
MATURITY = ["conceived", "designed", "implemented", "tested", "in_production", "deprecated"]
CONCURRENCY_MODES = ["etag_required", "etag_optional", "idempotency_by_header",
                     "idempotency_by_formula", "none_by_design", "none_unexplained",
                     "server_read_version"]
TRANSPORTS = ["http_rest", "json_rpc", "in_process", "ipc", "ui"]
TEST_LEVELS = ["unit", "integration", "ui", "contract"]
GAP_KINDS = ["unwritten", "harness", "unreachable"]

# `\Z`, not `$`: Python's `$` also matches before a final line feed, which an id read from a block
# scalar (`id: |`) ends with; JavaScript's does not (1.6.0).
OPERATION_ID = re.compile(r"^[a-z0-9]+(\.[a-z0-9-]+){2,}\Z")
STEP_ID = re.compile(r"^s[0-9]+-[a-z0-9-]+\Z")

EVIDENCE_FOR = {  # maturity level -> evidence key it must carry
    "implemented": "implemented",
    "tested": "tested",
    "in_production": "deployed",
}


# ── reading a field in its type (1.4.3) ──────────────────────────────────────
#
# A rule reads a field only in the type the format gives it: a list as a list, a map as a map, an
# id, a reference or a name as a string, a status as an integer. Any other value is absent to the
# rules, and the schema layer names its type. Before, a field of another type stopped this
# prototype with a traceback in 35 places, and `[]` counted as nothing here and as a value in the
# twin. An enumeration keeps its own rule: a value outside the list, of whatever type, is reported
# as JavaScript writes it. See the TypeScript twin.

def _list(value) -> list:
    return value if isinstance(value, list) else []


def _map(value) -> dict:
    return value if isinstance(value, dict) else {}


def _text(value):
    return value if isinstance(value, str) else None


def _status(value):
    """An integer, as Number.isInteger has it: `200.0` is 200, `true` is not a number."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value) if abs(value) <= 2 ** 53 else value
    return None


def _absent(value) -> bool:
    """Absent for a required key: not written, null, or an empty string."""
    return value is None or value == "" and isinstance(value, str)


class Finding:
    __slots__ = ("code", "detail", "severity")

    def __init__(self, code: str, detail: str, severity: str = "error"):
        self.code, self.detail, self.severity = code, detail, severity

    def __repr__(self) -> str:
        return f"{self.code}: {self.detail}"


def front_matter(path: str):
    """Return the parsed YAML front matter, or None if the file has none.

    Read by the twin's own parser, ported (yaml12.py, 1.6.0): the same values, and the same errors
    with the same line and column. PyYAML read a tab after a colon, U+2028 in a plain scalar and a
    file whose lines end in CR alone otherwise than the twin, and refused in other words.
    """
    text = front_matter_text(path)
    if text is None:
        return None
    return yaml12.load(text)


def is_contract(fm: dict) -> bool:
    """`usedesign_form: 1`, as the TypeScript twin tests it (`=== 1`): `true`, which Python counts
    equal to 1, makes a card of the file there, and made a contract of it here (1.4.3)."""
    value = fm.get("usedesign_form")
    return value == 1 and not isinstance(value, bool)


def front_matter_text(path: str):
    """The YAML between the fences, or None if the file has none."""
    # A byte-order mark must not decide whether a card parses, and bytes that are not UTF-8 must
    # not crash the run: read as the TypeScript twin reads (round 29). CRLF is LF there, and a CR
    # alone stays a CR; Python's universal newlines made it a line break (1.6.0).
    with open(path, encoding="utf-8-sig", errors="replace", newline="") as handle:
        text = handle.read().replace("\r\n", "\n")
    if not text.startswith("---"):
        return None
    end = text.find("\n---", 3)
    if end == -1:
        return None
    return text[3:end]


def schema_findings(path: str, form: bool = False) -> list[Finding]:
    """The card or contract at `path` against its published JSON Schema (1.4.3).

    The TypeScript twin runs the schema before the rules, and this prototype did not: a card with an
    id that is not an operation id, or with a key the schema does not know, failed there and passed
    here. Front matter the twin's YAML cannot read is its business, not the schema's.
    """
    try:
        data = yaml12.load(front_matter_text(path) or "")
    except yaml12.YAMLError:
        return []
    if not isinstance(data, dict):
        return []
    name = "form-contract.schema.json" if form else "operation-card.schema.json"
    return [Finding("schema_violation", message) for message in json_schema.messages(name, data)]


def source_findings(path: str) -> list[Finding]:
    """What the file says and no rule can see (round 38): a value YAML cut at ` #517`. The rules read
    the values, and there the rest of the sentence is already gone; only the text still has it."""
    return [Finding("value_cut_by_comment",
                    f"`{where}` (line {line}) is cut at `{mark}`: YAML reads ` #` and the rest of the line "
                    "as a comment — put the value in quotes or in a block (`>-`)", "warning")
            for where, line, mark in yaml12.cut_values(front_matter_text(path) or "")]


def why_unreadable(path: str) -> str:
    """Why a collected path cannot be opened as a file, or "" when it can (1.4.2).

    A link that leads nowhere and a file without read permission are entries a listing finds and
    a reader cannot open. This implementation stopped on both with a traceback; the TypeScript
    twin dropped the first unseen. The words are the same in both implementations.
    """
    if not os.path.exists(path):
        return "it is a link to a path that does not exist"
    if os.path.isdir(path):
        return "it is a directory"
    try:
        with open(path, "rb"):
            pass
    except OSError as e:
        return cause_of(e)
    return ""


class CannotRead(Exception):
    """An input the run cannot go past: it stops with the input's name and exit 2 (1.4.2)."""


def cause_of(e: OSError) -> str:
    """The cause of a system error, in the words both implementations print (1.4.2).

    A file another process holds open on Windows is a permission error here and EBUSY in the
    TypeScript twin, so it is "permission denied" in both.
    """
    if isinstance(e, PermissionError) or e.errno in (errno.EACCES, errno.EPERM, errno.EBUSY):
        return "permission denied"
    return errno.errorcode.get(e.errno, str(e)) if e.errno else str(e)


# ── Which files a pattern names (1.4.2) ───────────────────────────────────────────────────────
#
# The algorithm of the TypeScript twin's expandGlob, step for step, in place of Python's glob, so
# that both implementations collect the same files. Measured before the change: glob walked a loop
# of links to the system's depth limit (exponential time with two links per level), matched `[ab]`
# as a set and letters in either case on Windows, and the twin did none of these.

def _join(directory: str, name: str) -> str:
    """A name under a directory; a name that looks like a drive does not restart the path."""
    return directory + name if directory.endswith(os.sep) else directory + os.sep + name


def is_entry(path: str) -> bool:
    """Whether anything stands at `path`, a link that leads nowhere included.

    Only "does not exist" is absence: an entry the system lists and will not describe — no
    permission, a link made by another system — goes on to the reader, which names it.
    """
    try:
        os.lstat(path)
        return True
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        return True


def real_of(path: str) -> str:
    """The real path of `path`; for an entry the system will not resolve — a link that leads
    nowhere, on Windows a file without read permission — the real path of its directory and its
    own name, so that such an entry reached two ways is still one entry."""
    try:
        return os.path.realpath(path, strict=True)
    except OSError:
        pass
    try:
        return _join(os.path.realpath(os.path.dirname(path) or ".", strict=True), os.path.basename(path))
    except OSError:
        return os.path.abspath(path)


def listing(directory: str) -> list:
    """The entries of a directory a pattern walks into; one that cannot be listed stops the run
    with its name, as a file that cannot be opened does: the cards under it would go unseen."""
    try:
        with os.scandir(directory) as entries:
            return list(entries)
    except OSError as e:
        raise CannotRead(f"`{directory}` cannot be listed — {cause_of(e)}") from None


def _is_link(entry) -> bool:
    """A link as the TypeScript twin's Dirent sees one: a symbolic link, and on Windows any reparse
    point — a junction, a link made by WSL — which DirEntry.is_symlink() does not count."""
    if entry.is_symlink():
        return True
    if os.name != "nt":
        return False
    return bool(getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0) & 0x400)  # REPARSE_POINT


def _segment(segment: str):
    """One glob segment as a regular expression: `*` and `?` do not cross a separator."""
    return re.compile("".join("[^/\\\\]*" if ch == "*" else "[^/\\\\]" if ch == "?" else re.escape(ch)
                              for ch in segment), re.DOTALL)


def expand_glob(base: str, pattern: str) -> list[str]:
    """Expand a pattern relative to `base`. Supports `*`, `?` and `**`.

    Links to directories are followed, and a loop of them is walked once; a name that starts with
    a dot is matched only by a segment that starts with a dot, and `**` passes it over; `[` and `]`
    are plain characters; letter case counts. Every entry whose name matches is returned, a link
    that leads nowhere included, so that the reader names it; directories are not.
    """
    return _once(_expand(base, pattern))


def expand_globs(base: str, patterns: list[str]) -> list[str]:
    """Every file the patterns match, once however many of them reach it (1.4.3)."""
    keyed: dict[str, str] = {}
    for pattern in patterns:
        for path, real in _expand(base, pattern).items():
            keyed.setdefault(path, real)
    return _once(keyed)


def _kind(entry):
    """What a directory listing says an entry is: "dir", "file", or None for a link, which only
    the system can follow."""
    if _is_link(entry):
        return None
    return "dir" if entry.is_dir(follow_symlinks=False) else "file"


def _expand(base: str, pattern: str) -> dict[str, str]:
    """Every file `pattern` matches under `base`, with its real path — not yet once per file.

    What a directory listing told is not asked of the system again (1.4.3): an entry that is not a
    link is a file or a directory, and its real path is its directory's real path and its name. Only
    links and the names a pattern spells out are asked. `**` and a wildcard segment after it read
    each directory once: the segment is matched in the listing `**` walks with. Measured on 24 000
    files before the change: the listing read twice, and a real path, a type and an existence asked
    per file, cost the Python twin a third more than its glob had. See the TypeScript twin.
    """
    segments = [s for s in re.split(r"[\\/]+", pattern) if s]
    # Each path the walk stands at, with what is known of it: ("dir", real path), ("file", real
    # path), or None — to be asked of the system.
    current: dict = {os.path.abspath(base): None}
    index = 0
    while index < len(segments):
        segment = segments[index]
        last = index == len(segments) - 1
        found: dict = {}
        if segment == "**":
            after = None if last else segments[index + 1]
            fused = after is not None and after not in ("**", ".", "..") and bool(re.search(r"[*?]", after))
            if fused:
                matcher, dotted = _segment(after), after.startswith(".")
                index += 1
                last = index == len(segments) - 1
            for directory, known in current.items():
                if known is None and not os.path.isdir(directory) or known is not None and known[0] != "dir":
                    continue
                # Each directory carries its real path and those of the directories above it: a
                # link back to one of them would be walked forever and is walked once. The system
                # is asked for a real path only at the start and at a link; below that, the
                # parent's real path and the name are it.
                stack = [(directory, real_of(directory), [])]
                while stack:
                    here, real, above = stack.pop()
                    looped = real in above
                    if not fused:
                        found.setdefault(here, ("dir", real))
                        if looped:
                            continue
                    for entry in listing(here):
                        name = entry.name
                        path = _join(here, name)
                        kind = _kind(entry)
                        linked_dir = None  # whether a link leads to a directory, asked once
                        if fused and not (name.startswith(".") and not dotted) and matcher.fullmatch(name):
                            if kind is None:
                                linked_dir = os.path.isdir(path)
                            if last or kind == "dir" or linked_dir:
                                found.setdefault(path, (kind, _join(real, name)) if kind else None)
                        # A directory a link leads back to is matched in, not walked again.
                        if looped or name.startswith("."):
                            continue
                        if kind == "dir":
                            stack.append((path, _join(real, name), above + [real]))
                        elif kind is None and (os.path.isdir(path) if linked_dir is None else linked_dir):
                            stack.append((path, real_of(path), above + [real]))
                        elif last and not fused:
                            found.setdefault(path, (kind, _join(real, name)) if kind else None)
        elif segment in (".", ".."):
            for directory in current:
                found.setdefault(os.path.normpath(_join(directory, segment)), None)
        elif not re.search(r"[*?]", segment):
            for directory in current:
                found.setdefault(_join(directory, segment), None)
        else:
            matcher = _segment(segment)
            dotted = segment.startswith(".")
            for directory, known in current.items():
                if known is None and not os.path.isdir(directory) or known is not None and known[0] != "dir":
                    continue
                real = None  # the directory's real path, asked once and only if a match needs it
                for entry in listing(directory):
                    if (entry.name.startswith(".") and not dotted) or not matcher.fullmatch(entry.name):
                        continue
                    path = _join(directory, entry.name)
                    kind = _kind(entry)
                    if last or kind == "dir" or kind is None and os.path.isdir(path):
                        if kind and real is None:
                            real = real_of(directory)
                        found.setdefault(path, (kind, _join(real, entry.name)) if kind else None)
        current = found
        index += 1
    keyed: dict[str, str] = {}
    for path, known in current.items():
        if known is None:
            if is_entry(path) and not os.path.isdir(path):
                keyed[path] = real_of(path)
        elif known[0] == "file":
            keyed[path] = known[1]
    return keyed


# ── What the user reads (SPEC §5.7, round 28) ─────────────────────────────────────────────────
#
# A covers_outcomes value may carry context around the words the user reads — where the line
# appears, why, which code renders it — and those words go inside «…» or “…”. Round 28 measured
# authors who re-measured a screen and wrote that context into every refusal: each value became
# unique, and refusals sharing one status line stopped being reported. So the key compares the
# quoted words. It is computed from the 1.2 key (strip + lower; casefold(lower(x)) == casefold(x)
# on every code point, and NFC is a function of its input), so every pair 1.2 reported is still
# reported.

QUOTE_PAIRS = {"«": "»", "“": "”"}  # «…» and “…”
QUOTE_OPENERS = {closer: opener for opener, closer in QUOTE_PAIRS.items()}


def quoted_spans(text: str) -> list[str]:
    """Every outermost «…» or “…” span, in order.

    Quotes pair as brackets do, each kind on its own: a quote of the same kind nests and belongs
    to the outer span; a quote of the other kind inside a span is plain text. A closer with no
    opener is ignored; an opener never closed opens nothing, and the quotes after it are still
    read. One pass pairs every quote, a second takes the outermost pairs — linear in the length,
    so a value of a thousand unclosed openers costs what a value of a thousand letters does.
    """
    closer_at: dict[int, int] = {}  # where each opener that is closed closes
    open_at: dict[str, list[int]] = {opener: [] for opener in QUOTE_PAIRS}
    for pos, ch in enumerate(text):
        if ch in QUOTE_PAIRS:
            open_at[ch].append(pos)
        elif ch in QUOTE_OPENERS:
            stack = open_at[QUOTE_OPENERS[ch]]
            if stack:  # a closer with no opener is ignored
                closer_at[stack.pop()] = pos
    spans: list[str] = []
    i, n = 0, len(text)
    while i < n:
        end = closer_at.get(i)  # an opener never closed is not in the map: it opens nothing
        if end is None:
            i += 1
        else:
            spans.append(text[i + 1:end])
            i = end + 1
    return spans


def shown_words(span: str) -> list[str]:
    """Every code point that is not a letter, a mark or a number (category L, M or N) read as a
    space — a vowel sign or an accent belongs to the word before it. A mark is a word character
    only when it follows one (a letter, a number, or a mark already attached): a mark after a
    space, a glyph or the start of the span reads as a space — the U+FE0F after an emoji that is
    a symbol, such as ⚠, and a keycap after # or *. After a letter or a digit the U+FE0F stays
    in the word: ℹ (U+2139) is a letter, and a keycap on a digit keeps both its marks."""
    shown = []
    attached = False  # the code point before was read as a word character
    for ch in span:
        category = unicodedata.category(ch)[0]
        attached = category in "LN" or (category == "M" and attached)
        shown.append(ch if attached else " ")
    return "".join(shown).split()


def shown_key(value: str) -> tuple:
    """The key outcomes_indistinguishable groups by.

    The value is stripped, case-folded and NFC-normalised first — folding before NFC, in that
    order — so an accent typed as a separate mark after its letter reads as the composed letter
    (SPEC §5.7 names the few sequences that do not). Then the kept quoted spans as a set — a span
    is kept when it has two words or more of at least two letters (marks and numbers do not
    count), so a glyph or a single word, such as «!» or «OK», is not a message. With no span kept,
    the whole value, stripped, case-folded and NFC-normalised (1.2 lowercased; folding and
    normalising only add matches). A set of spans never equals a whole value: the two keys are
    tagged apart.
    """
    folded = unicodedata.normalize("NFC", yaml12.js_trim(value).casefold())
    kept = set()
    for span in quoted_spans(folded):
        words = shown_words(span)
        long_words = [w for w in words if sum(unicodedata.category(ch)[0] == "L" for ch in w) >= 2]
        if len(long_words) >= 2:
            kept.add(" ".join(words))
    if kept:
        return ("quoted", frozenset(kept))
    return ("whole", folded)


# ── The line and its place, written apart (SPEC §5.7, round 30) ───────────────────────────────
#
# Round 30 measured a pilot catalogue whose values tell a whole screen story — what flickers,
# what is reread, which footer comes back — with the one line that differs quoted among the
# buttons and statuses. Quoting the context joined some refusals and split others; the pair says
# which line it is. `shows` is compared, `where` is not: the same words in two places tell the
# user the same thing, and a place has more spellings than a line. The TypeScript twin is
# impl/typescript/src/validate.ts `pairProblem` / `pairsKey`; the two must agree.

PAIR_KEYS = ("shows", "where", "note")

# Round 35 measured a pilot catalogue of 114 cards: of 180 outcomes in 53 groups, 69 were called
# unreachable from their screen in prose, and 12 groups held no two outcomes a user could reach —
# warnings about nothing anyone can see. `unreachable` says so in a field, with the reason; such an
# outcome is compared with nothing. `shows` and `where` may stay, for the reader, and are not
# compared. The same round gave a screen a way to say that outcomes it shows alike are shown alike
# on purpose: `same_line` beside `covers_outcomes`, each entry naming one whole group and why.
# Both are counted on the summary, so what a card silenced is a number and not prose. The
# TypeScript twin is `UNREACHABLE_KEYS` / `readSameLine`; the two must agree.
UNREACHABLE_KEYS = ("unreachable", "shows", "where", "note")
SAME_LINE_KEYS = ("outcomes", "reason")

# Round 36 measured the same catalogue's 23 outcomes written as null, "not shown": 10 said in
# prose why the screen stays silent — the client swallows the refusal, or there is nothing to
# show — and 3 of those waited for a decision on what to show. Null had to carry both. `silent`
# holds the reason for a silence that is decided; beside it a pair keeps only `note`, since a
# screen that shows nothing has no line and no place for one. A silence nobody has decided stays
# null, and its warning is what remembers the question. The TypeScript twin is `SILENT_KEYS`.
SILENT_KEYS = ("silent", "note")


class Declared:
    """What cards declared on purpose, counted across a run (rounds 35 and 36): the summary prints them."""
    __slots__ = ("unreachable", "shown_alike", "silent")

    def __init__(self):
        self.unreachable = 0
        self.shown_alike = 0
        self.silent = 0


def declares_unreachable(value) -> bool:
    return isinstance(value, dict) and "unreachable" in value


def declares_silent(value) -> bool:
    return isinstance(value, dict) and "silent" in value


def line_key(shows: str) -> str:
    """One line of a pair: rules 1 and 3, with no floor — `shows` is the line by declaration, and
    the floor exists only to tell a message from a button quoted beside it. A line with no word
    left, such as a lone ✓, is compared as rule 1 leaves it."""
    folded = unicodedata.normalize("NFC", yaml12.js_trim(shows).casefold())
    words = shown_words(folded)
    return " ".join(words) if words else folded


def pair_problem(value) -> str | None:
    """What is wrong with a covers_outcomes value that is not text or null, or None when it is a
    pair {shows, where, note?} or a list of two or more of them."""
    if declares_unreachable(value):
        extra = next((key for key in value if key not in UNREACHABLE_KEYS), None)
        if extra is not None:
            return (f"declares `unreachable` beside `{extra}` — beside the reason a pair may keep "
                    "`shows`, `where` and `note`")
        if not _text(value["unreachable"]):
            return "has an `unreachable` that is empty or not text — the reason is what the field records"
        for key in ("shows", "where", "note"):
            if key in value and not _text(value[key]):
                return f"declares `unreachable` with a `{key}` that is empty or not text"
        return None
    if declares_silent(value):
        extra = next((key for key in value if key not in SILENT_KEYS), None)
        if extra is not None:
            return (f"declares `silent` beside `{extra}` — beside the reason a pair may keep only "
                    "`note`: a screen that shows nothing has no line to quote")
        if not _text(value["silent"]):
            return "has a `silent` that is empty or not text — the reason is what the field records"
        if "note" in value and not _text(value["note"]):
            return "declares `silent` with a `note` that is empty or not text"
        return None
    if not isinstance(value, (list, dict)):
        return "is written as neither text, null, a pair {shows, where} nor a list of pairs"
    if isinstance(value, list) and len(value) < 2:
        return "is a list of fewer than two pairs — one line is written as the pair itself"
    for pair in value if isinstance(value, list) else [value]:
        if not isinstance(pair, dict):
            return "is a list with an entry that is not a pair {shows, where}"
        if "unreachable" in pair:
            return ("has `unreachable` on one of its lines — an outcome the screen cannot reach is "
                    "one pair, not a line of a list")
        if "silent" in pair:
            return ("has `silent` on one of its lines — an outcome the screen stays silent about is "
                    "one pair, not a line of a list")
        problem = _line_problem(pair)
        if problem is not None:
            return problem
    return None


def _line_problem(pair: dict) -> str | None:
    """What is wrong with one pair {shows, where, note?}, or None."""
    extra = next((key for key in pair if key not in PAIR_KEYS), None)
    if extra is not None:
        return f"has a pair with `{extra}` — a pair holds `shows`, `where` and `note`"
    for key in ("shows", "where"):
        if not _text(pair.get(key)):
            return f"has a pair whose `{key}` is missing, empty or not text"
    if "note" in pair and not _text(pair["note"]):
        return "has a pair whose `note` is empty or not text"
    return None


# Round 37, from a desktop application's cards: an outcome came, and the status line went on saying
# what it had said before the press. The screen before the press is one for every outcome, so
# `before` stands on the interface, beside the map. See the TypeScript twin.

def before_problem(value) -> str | None:
    """What is wrong with an interface's `before`, or None: a pair, or a list of two or more."""
    if not isinstance(value, (list, dict)):
        return "is written as neither a pair {shows, where} nor a list of pairs"
    if isinstance(value, list) and len(value) < 2:
        return "is a list of fewer than two pairs — one line is written as the pair itself"
    for pair in value if isinstance(value, list) else [value]:
        if not isinstance(pair, dict):
            return "is a list with an entry that is not a pair {shows, where}"
        problem = _line_problem(pair)
        if problem is not None:
            return problem
    return None


def pairs_key(value) -> tuple:
    """The key outcomes_indistinguishable groups a pair, or a list of pairs, by: the set of its
    lines, beside the quoted spans of a text value — a pair and a text value that quotes that line
    alone compare equal, so a screen half rewritten into pairs still reports its shared lines."""
    pairs = value if isinstance(value, list) else [value]
    return ("quoted", frozenset(line_key(pair["shows"]) for pair in pairs))


def lines_of(key: tuple) -> frozenset:
    """The lines a key was made of: those of a pair, or the kept quoted spans of a text; none for a
    whole value."""
    return key[1] if key[0] == "quoted" else frozenset()


def unproven_steps(steps: list) -> str:
    """What `step_unproven` says of a card's steps, one or several; `check` says it in the same words."""
    named = ", ".join(f"`{sid}`" for sid in steps)
    return (f"steps {named} have no test and no declared gap" if len(steps) > 1
            else f"step {named} has no test and no declared gap")


def read_same_line(value, covers: dict) -> tuple[list[list[str]], list[str]]:
    """The groups an interface declares shown alike on purpose (round 35), each entry the names of
    one whole group, and what is wrong with the entries that cannot be read. An entry that names an
    outcome the map does not show — null, unreachable, absent — names no group, so it is malformed;
    so is an outcome named in two entries, since an outcome sits in one group."""
    entries: list[list[str]] = []
    problems: list[str] = []
    if not isinstance(value, list) or not value:
        return entries, ["`same_line` is written as something other than a list of {outcomes, reason}"]
    named: set[str] = set()
    for entry in value:
        problem = _same_line_problem(entry, covers, named)
        if problem is not None:
            problems.append(problem)
            continue
        ids = list(entry["outcomes"])
        named.update(ids)
        entries.append(ids)
    return entries, problems


def _same_line_problem(entry, covers: dict, named: set[str]) -> str | None:
    if not isinstance(entry, dict):
        return "`same_line` has an entry that is not {outcomes, reason}"
    extra = next((key for key in entry if key not in SAME_LINE_KEYS), None)
    if extra is not None:
        return f"`same_line` has an entry with `{extra}` — an entry holds `outcomes` and `reason`"
    ids = entry.get("outcomes")
    if not isinstance(ids, list) or len(ids) < 2 or not all(_text(i) for i in ids):
        return "`same_line` has an entry whose `outcomes` is not a list of two or more outcome names"
    if not _text(entry.get("reason")):
        return ("`same_line` has an entry whose `reason` is missing, empty or not text — the reason "
                "is what the entry records")
    seen: set[str] = set()
    for oid in ids:
        if oid in seen:
            return f"`same_line` names `{oid}` twice in one entry"
        seen.add(oid)
        if oid not in covers:
            return f"`same_line` names `{oid}`, which covers_outcomes does not hold"
        shown = covers[oid]
        if shown is None or declares_unreachable(shown) or declares_silent(shown):
            return (f"`same_line` names `{oid}`, which this screen does not show — only outcomes "
                    "it shows can be shown alike")
        if oid in named:
            return f"`same_line` names `{oid}` in two entries — an outcome is in one group"
    return None


def validate(fm: dict, filename: str = "", known_ids: set[str] | None = None,
             tally: Declared | None = None) -> list[Finding]:
    """Validate one card. `known_ids` enables cross-card reference warnings."""
    out: list[Finding] = []

    def err(code: str, detail: str):
        out.append(Finding(code, detail))

    def warn(code: str, detail: str):
        out.append(Finding(code, detail, "warning"))

    for field in REQUIRED:
        if field not in fm:
            err("missing_required_field", f"`{field}` is absent")

    # An id written as something other than text is still a malformed id (1.4.4); see the TypeScript twin.
    if not _absent(fm.get("id")) and _text(fm.get("id")) is None:
        err("malformed_operation_id", "`id` is not text, so it is not <area>.<object>.<action>")
    card_id = _text(fm.get("id")) or ""
    if card_id and not OPERATION_ID.match(card_id):
        err("malformed_operation_id", f"`{card_id}` is not <area>.<object>.<action>")
    if filename and card_id and os.path.splitext(filename)[0] != f"{card_id}.op":
        warn("filename_mismatch", f"file name does not match id `{card_id}`")

    if "scenario" not in fm and "serves_step" not in fm:
        err("no_owner", "neither `scenario` nor `serves_step` is present")

    maturity = fm.get("maturity")
    # `maturity: null` is outside the six too, as the twin reads it (1.4.3).
    if "maturity" in fm and maturity not in MATURITY:
        err("invalid_enum_value", f"maturity `{json_schema.js_string(maturity)}` is not one of {','.join(MATURITY)}")

    # `data_transition.from` may be a SET (round 18): an operation departing from any of several
    # states. One state is written as a string; a one-element set is that string wearing brackets.
    from_value = _map(fm.get("data_transition")).get("from")
    if isinstance(from_value, list):
        if len(from_value) < 2:
            err("malformed_transition",
                "`data_transition.from` as a set needs at least two states — one state is written as a string")
        if len({json_schema.js_string(s) for s in from_value}) != len(from_value):
            err("malformed_transition", "`data_transition.from` lists the same state twice")

    # ── steps ────────────────────────────────────────────────────────────────
    steps = _list(fm.get("steps"))
    step_lines = [_map(step) for step in steps]
    # In the order the card writes them, as the TypeScript twin's Set keeps them: a set here put the
    # `step_unproven` warnings in an order that changed from run to run (1.4.3).
    step_ids: dict[str, None] = {}
    for step in step_lines:
        sid = _text(step.get("id")) or ""
        if not STEP_ID.match(sid):
            err("malformed_step_id", f"`{sid}` is not s<N>-<name>")
        elif sid in step_ids:
            err("duplicate_step_id", f"`{sid}` appears more than once")
        step_ids[sid] = None

    # ── maturity vs evidence ─────────────────────────────────────────────────
    evidence = _map(fm.get("maturity_evidence"))
    tests = _list(fm.get("tests"))
    if isinstance(maturity, str) and maturity in EVIDENCE_FOR:
        # Every level implies the ones below it.
        for level in ("implemented", "tested", "in_production"):
            if MATURITY.index(maturity) >= MATURITY.index(level):
                key = EVIDENCE_FOR[level]
                if key not in evidence:
                    err("maturity_without_evidence",
                        f"`{maturity}` claimed without `maturity_evidence.{key}`")
    if maturity in ("tested", "in_production") and not tests:
        err("maturity_without_tests", f"`{maturity}` claimed with an empty `tests[]`")
    # `maturity_evidence.tested` is advisory prose — but a leading number is a claim that rots by
    # hand ("5 tests" kept after the sixth was cited); the product's cards were kept in step by hand three times in one day.
    # A number is the claim itself, as the twin reads it (`1.5` too); text opens with one or not.
    tested_prose = evidence.get("tested")
    said = None
    if isinstance(tested_prose, (int, float)) and not isinstance(tested_prose, bool):
        said = json_schema.js_string(tested_prose)
        stale = tested_prose != len(tests)
    elif isinstance(tested_prose, str):
        tested_match = re.match("[" + re.escape(yaml12.JS_SPACE) + "]*([0-9]+)", tested_prose)
        if tested_match:
            said = tested_match.group(1)
            stale = int(said) != len(tests)
    if said is not None and stale:
        warn("tested_count_mismatch",
             f"maturity_evidence.tested says {said}, tests[] lists {len(tests)} — the count went stale")

    # ── concurrency ──────────────────────────────────────────────────────────
    concurrency = _map(fm.get("concurrency"))
    mode = concurrency.get("mode")
    if "mode" in concurrency and mode not in CONCURRENCY_MODES:
        err("invalid_enum_value",
            f"concurrency.mode `{json_schema.js_string(mode)}` is not one of {','.join(CONCURRENCY_MODES)}")
    if _text(mode) and mode != "etag_required" and not _text(concurrency.get("rationale")):
        err("relaxation_without_rationale", f"mode `{mode}` weakens protection without a rationale")
    if mode == "idempotency_by_formula" and not _text(concurrency.get("formula")):
        err("missing_required_field", "idempotency_by_formula without `formula`")
    # Round 24: a soft delete that reads no If-Match between two neighbours that require one,
    # with nothing in the code to say why. `none_by_design` asserts an intent nobody measured;
    # this mode records the absence and keeps it visible in every run until it is explained.
    if mode == "none_unexplained":
        warn("concurrency_unexplained",
             "concurrency.mode is `none_unexplained` — no precondition is read and the code gives "
             "no reason; a measured absence, kept visible until it is explained (`none_by_design`) "
             "or closed (an `etag_*` mode)")

    # ── interfaces ───────────────────────────────────────────────────────────
    interfaces = _map(fm.get("interfaces"))
    if not interfaces:
        err("missing_required_field", "at least one interface is required")
    for name, iface in interfaces.items():
        transport = _map(iface).get("transport")
        if _absent(transport):
            err("missing_transport", f"interface `{name}` does not declare a transport")
        elif transport not in TRANSPORTS:
            err("invalid_enum_value",
                f"interface `{name}`: transport `{json_schema.js_string(transport)}` is unknown")
        for ref in _list(_map(iface).get("covers_steps")):
            if isinstance(ref, str) and ref not in step_ids:
                err("unknown_step_reference", f"interface `{name}` covers unknown step `{ref}`")

    # ── tests ────────────────────────────────────────────────────────────────
    covered: set[str] = set()
    for test in map(_map, tests):
        test_id = _text(test.get("id")) or ""
        refs = test.get("covers")
        refs = refs if isinstance(refs, list) else [refs]
        for ref in refs:
            if not isinstance(ref, str):
                continue
            if ref not in step_ids:
                err("unknown_step_reference", f"test `{test_id}` covers unknown step `{ref}`")
            covered.add(ref)
        if "level" in test and test["level"] not in TEST_LEVELS:
            err("invalid_enum_value",
                f"test `{test_id}`: level `{json_schema.js_string(test['level'])}` is unknown")

    gap_entries = [entry for entry in _list(fm.get("coverage_gaps")) if isinstance(entry, dict)]
    # In the card's order, as the twin's Set keeps them.
    gaps = dict.fromkeys(entry["step"] for entry in gap_entries if isinstance(entry.get("step"), str))
    for gap in gaps:
        if gap not in step_ids:
            err("unknown_step_reference", f"coverage_gaps names unknown step `{gap}`")
    for entry in gap_entries:
        # `kind: null` is a kind outside the three too, as the TypeScript twin reads it (1.4.3);
        # here it passed, and without the schema the card was valid.
        if "kind" in entry and entry["kind"] not in GAP_KINDS:
            err("invalid_enum_value", f"coverage_gaps `{_text(entry.get('step')) or ''}`: kind "
                f"`{json_schema.js_string(entry['kind'])}` is not one of {','.join(GAP_KINDS)}")

    # ── a variant of another operation (SPEC 5.2e) ──────────────────────────────────────────────
    # Only what the card itself can show: the inherited steps are its own listed steps, and the
    # shared code is its own evidence. Whether the original agrees is check 2's question.
    inherited_steps: set[str] = set()
    variant = fm.get("variant_of")
    if isinstance(variant, dict):
        for sid in _list(variant.get("inherits")):
            if not isinstance(sid, str):
                continue
            if sid not in step_ids:
                err("variant_inherits_unlisted_step",
                    f"`variant_of.inherits` names `{sid}`, which is not one of this card's steps — "
                    "a variant lists every step it runs")
            inherited_steps.add(sid)
        implemented = evidence.get("implemented")
        shared = variant.get("shared")
        if "implemented" in evidence and isinstance(shared, str):
            items = implemented if isinstance(implemented, list) else [implemented]
            # Trimmed as JavaScript trims, and `:N` with the digits 0–9 only, as there (1.6.0).
            own = [re.sub(r":[0-9]+\Z", "", yaml12.js_trim(part))
                   for item in items if isinstance(item, str) for part in item.split("+")]
            shared = re.sub(r":[0-9]+\Z", "", yaml12.js_trim(shared))
            if shared not in own:
                err("variant_shared_not_implemented",
                    f"`variant_of.shared` `{shared}` is not in this card's `maturity_evidence.implemented`")

    # ── a step where the call can end early (SPEC 5.3, round 32) ────────────────────────────────
    # The list of steps is the order of the usual path. A step with `short_circuit` says the call
    # may end there: on that path only the later steps named in `runs_again` run. The card cannot
    # show which steps the code skips — only that what it says is about its own later steps, and
    # that a request part the short path does not bind is answered for. See the TypeScript twin.
    for index, step in enumerate(steps):
        fields = _map(step)
        if "short_circuit" not in fields:
            continue
        sid = _text(fields.get("id")) or ""
        short = fields["short_circuit"]
        if not isinstance(short, dict):
            err("short_circuit_malformed",
                f"step `{sid}`: `short_circuit` is not a map of `when`, `returns` and the later steps that still run")
            continue
        for key in ("when", "returns"):
            if not _text(short.get(key)):
                err("short_circuit_malformed",
                    f"step `{sid}`: `short_circuit.{key}` is absent — a short path says when it is taken and what it answers")
        for key in ("runs_again", "binds", "unbound"):
            if key in short and not isinstance(short[key], list):
                err("short_circuit_malformed", f"step `{sid}`: `short_circuit.{key}` is not a list")
        later = {_text(_map(following).get("id")) or "" for following in steps[index + 1:]}
        for again in _list(short.get("runs_again")):
            if not isinstance(again, str):
                continue
            if again not in step_ids:
                err("short_circuit_unknown_step",
                    f"step `{sid}`: `short_circuit.runs_again` names `{again}`, which is not one of this card's steps")
            elif again not in later:
                err("short_circuit_step_not_after",
                    f"step `{sid}`: `short_circuit.runs_again` names `{again}`, which does not stand after it — "
                    "on the short path only later steps can run")
        unbound = [part for part in _list(short.get("unbound")) if isinstance(part, str)]
        if unbound and not _text(short.get("on_unbound")):
            warn("guard_bypassable",
                 f"step `{sid}`: the short path does not bind {', '.join(f'`{part}`' for part in unbound)}, and "
                 "`on_unbound` does not say what a call that differs there receives — a guard that reads it is "
                 "answered with another call's response")

    # One finding for the card, its steps named in it (round 37): 97 steps of 24 cards written ahead
    # of their tests printed 97 lines, and the 11 about what the user reads stood among them.
    unproven = [sid for sid in step_ids
                if sid not in covered and sid not in gaps and sid not in inherited_steps]
    if unproven:
        warn("step_unproven", unproven_steps(unproven))

    # ── outcomes, continuation, parameters ───────────────────────────────────
    #
    # Three rules that need nothing but the card itself. Each guards a field that would
    # otherwise be a claim nobody can be wrong about — and nobody maintains those.
    outcomes = [_map(o) for o in _list(fm.get("outcomes"))]
    outcome_ids = {o["id"] for o in outcomes if isinstance(o.get("id"), str)}

    def violation(step: dict) -> dict:
        return _map(step.get("on_violation"))

    for name, iface in interfaces.items():
        declared = [code for code in map(_status, _list(_map(iface).get("responses"))) if code is not None]
        if not declared:            # the field is optional; absent is not a claim
            continue
        returned: dict[int, str] = {}
        for step in step_lines:
            code = _status(violation(step).get("http"))
            if code is not None:
                returned[code] = f"step `{_text(step.get('id')) or ''}`"
        for outcome in outcomes:
            code = _status(outcome.get("http"))
            if code is not None:
                returned[code] = f"outcome `{_text(outcome.get('id')) or ''}`"
        for code, who in returned.items():
            if code not in declared:
                err("undeclared_response",
                    f"interface `{name}`: {who} returns {json_schema.js_string(code)}, absent from `responses`")

    # A violated step that answers with success is either a typo or not a violation at all. The
    # second case is real: a bulk operation reports per-item failures inside a 200, and the shape
    # of `steps[]` — violated, therefore stopped, therefore an error code — does not fit it.
    per_item = fm.get("per_item")
    for step in step_lines:
        code = _status(violation(step).get("http"))
        sid = _text(step.get("id")) or ""
        if code is not None and 200 <= code < 300:
            if isinstance(per_item, dict):
                # With `per_item` there is a true place for this, so writing it falsely is a
                # mistake rather than a shortage of vocabulary.
                err("per_item_failure_as_violation",
                    f"step `{sid}` answers {code}; this card declares `per_item`, so a "
                    "per-item failure belongs there and carries no status")
            else:
                warn("violation_with_success_status",
                     f"step `{sid}` is violated yet answers {code} — either a typo, or "
                     "this is a per-item failure and belongs in `per_item`")

    # `after` may name an outcome or a job state. Axis F was designed from one example and its
    # rule was fitted to it; a request thread suspends on `done`, a job state, and waits there
    # for a person.
    continuation = fm.get("continuation")
    if isinstance(continuation, dict):
        job_states = _list(_map(fm.get("async_execution")).get("job_states"))
        after = _text(continuation.get("after")) or ""
        if after not in outcome_ids and after not in job_states:
            err("continuation_without_outcome",
                f"`continuation.after` names `{after}`, "
                "which is neither a declared outcome nor a job state")

    # ── covers_outcomes ──────────────────────────────────────────────────────
    #
    # Round 10, from tracing one real button: of the four outcomes the server declares, the
    # screen showed two and swallowed two in a bodyless catch — a rollback indistinguishable
    # from success. The card had no way to say it. This map is that way. The rule is
    # deliberately asymmetric: once the map exists, a MISSING outcome is an error, while an
    # outcome explicitly mapped to null is only a warning. It forbids silent gaps, not honest ones.
    #
    # The vocabulary is what THIS INVOCATION can end with — not everything the record will ever
    # be. Round 11: the rule demanded that a *create* screen display `checking`, `executing`,
    # `done`, `rejected`, `failed`, `archived` — job states the call never returns, reached later
    # and watched through `observe_via`, a different operation with a screen of its own.
    outcome_vocabulary: dict[str, str] = {}
    for outcome in outcomes:
        if _text(outcome.get("id")):
            outcome_vocabulary[outcome["id"]] = "outcomes"
    transition = fm.get("data_transition")
    if isinstance(transition, dict):
        raw_to = transition.get("to")
        targets = raw_to if isinstance(raw_to, list) else [raw_to]
        for target in targets:
            if _text(target):
                outcome_vocabulary[target] = "data_transition.to"
    for step in step_lines:
        error_id = _text(violation(step).get("error"))
        if error_id:
            outcome_vocabulary[error_id] = f"step `{_text(step.get('id')) or ''}`"
    # Per-item failures belong here and job states do not. A per-item failure arrives in THIS
    # call's response — the user is watching the screen when it happens; a job state is the
    # record's later life, seen through `observe_via`. Round 11 measured a bulk screen that
    # discards the response body: ten selected, three rejected inside a 200, nothing shown.
    for failure in _list(_map(per_item).get("failures")):
        code = _text(_map(failure).get("code"))
        if code:
            outcome_vocabulary[code] = "per_item failure"
    # Round 23 wrote two read cards whose screens could describe every refusal and not the one
    # ending the user came for. A read has no `data_transition.to`, and with a single ending no
    # `outcomes[]` either — the list exists only for endings that differ in shape — so the
    # vocabulary held the failures and nothing else. `ok` is the name of that default success.
    # It is in the vocabulary exactly when the operation names no success of its own; beside
    # named successes it is the residue of a template.
    named_successes = [oid for oid, where in outcome_vocabulary.items()
                       if where in ("outcomes", "data_transition.to")]
    has_default_success = not named_successes
    for name, iface in interfaces.items():
        covers = _map(iface).get("covers_outcomes")
        if not isinstance(covers, dict):
            if "same_line" in _map(iface):
                err("malformed_same_line",
                    f"interface `{name}`: `same_line` names outcomes, and the interface has no "
                    "covers_outcomes map to name them from")
            if "before" in _map(iface):
                err("malformed_before",
                    f"interface `{name}`: `before` is what the screen shows before the press, and the "
                    "interface has no covers_outcomes map to compare it with")
            continue
        for oid, shown in covers.items():
            if shown is None or isinstance(shown, str):
                continue
            problem = pair_problem(shown)
            if problem is not None:
                err("malformed_outcome_pair", f"interface `{name}`: outcome `{oid}` {problem}")
            elif declares_unreachable(shown) and tally is not None:
                tally.unreachable += 1
            elif declares_silent(shown) and tally is not None:
                tally.silent += 1
        for key in covers:
            if key == "ok":
                if not has_default_success:
                    named = ", ".join(f"`{i}`" for i in named_successes)
                    err("ok_reserved",
                        f"interface `{name}`: `ok` is reserved for the default success, and this "
                        f"operation names its successes: {named} — write those instead")
                continue
            if key not in outcome_vocabulary:
                err("covers_unknown_outcome",
                    f"interface `{name}`: covers_outcomes names `{key}`, which no outcome, "
                    "transition target, or violation declares")
        for oid, where in outcome_vocabulary.items():
            if oid not in covers:
                err("outcome_not_covered",
                    f"interface `{name}`: outcome `{oid}` ({where}) is absent from "
                    "covers_outcomes — write it, even as null")
            elif covers[oid] is None:
                warn("outcome_unshown",
                     f"interface `{name}`: outcome `{oid}` is declared not shown to the user")
        # A warning, not an error: cards written before round 23 had no way to name the success,
        # and a gate must not turn red on them for a word that did not exist when they were written.
        if has_default_success:
            if "ok" not in covers:
                warn("default_success_uncovered",
                     f"interface `{name}`: the default success has no line in covers_outcomes — "
                     "write `ok:`, even as null")
            elif covers["ok"] is None:
                warn("outcome_unshown",
                     f"interface `{name}`: outcome `ok` is declared not shown to the user")

        # Shown, but shown as the same thing. Between "the user sees it" and "the user sees
        # nothing" sits the state nobody notices: two different endings wearing one sentence.
        # Measured on a real screen — 401 and 403 both surfaced as the same «попробуйте ещё раз»,
        # so the user who must give consent is told to retry, and retrying can never work.
        # Round 28: the words compared are the quoted ones, not the whole value (shown_key).
        # Round 30: a pair is compared by its lines (pairs_key); a malformed one is reported above
        # and compared with nothing. Round 35: an outcome declared unreachable is compared with
        # nothing, and a group `same_line` names whole is accepted and counted; a group that grew
        # or split is reported again, and so is the entry that named it. Round 36: an outcome the
        # screen stays silent about shows no line and is compared with nothing.
        # Round 37: what the screen already showed before the press, when the interface says so. An
        # outcome whose every line was there is no news to the user, whatever it means on the server.
        already: frozenset = frozenset()
        if "before" in _map(iface):
            before = _map(iface)["before"]
            problem = before_problem(before)
            if problem is not None:
                err("malformed_before", f"interface `{name}`: `before` {problem}")
            else:
                already = lines_of(pairs_key(before))
        by_text: dict[tuple, list[str]] = {}
        for oid, shown in covers.items():
            if isinstance(shown, str):
                key = shown_key(shown)
            elif (shown is not None and not declares_unreachable(shown) and not declares_silent(shown)
                  and pair_problem(shown) is None):
                key = pairs_key(shown)
            else:
                continue
            by_text.setdefault(key, []).append(oid)
            lines = lines_of(key)
            if lines and lines <= already:
                warn("outcome_unchanged",
                     f"interface `{name}`: outcome `{oid}` shows only what the screen already showed "
                     "before the press — the user cannot tell that anything happened")
        if "same_line" in _map(iface):
            entries, problems = read_same_line(_map(iface)["same_line"], covers)
        else:
            entries, problems = [], []
        for problem in problems:
            err("malformed_same_line", f"interface `{name}`: {problem}")
        accepted: set[int] = set()
        for ids in by_text.values():
            if len(ids) < 2:
                continue
            entry = next((index for index, names in enumerate(entries)
                          if len(names) == len(ids) and all(i in ids for i in names)), -1)
            if entry >= 0:
                accepted.add(entry)
                if tally is not None:
                    tally.shown_alike += 1
                continue
            shown_ids = ", ".join(f"`{i}`" for i in ids)
            warn("outcomes_indistinguishable",
                 f"interface `{name}`: outcomes {shown_ids} are shown identically — "
                 "the user cannot tell them apart")
        for index, names in enumerate(entries):
            if index in accepted:
                continue
            named_ids = ", ".join(f"`{i}`" for i in names)
            warn("same_line_unmatched",
                 f"interface `{name}`: same_line names {named_ids}, which are not one group shown "
                 "alike — the group it accepted has grown, split or gone")

    for name, iface in interfaces.items():
        for parameter in map(_map, _list(_map(iface).get("parameters"))):
            pname = _text(parameter.get("name"))
            if parameter.get("handling") != "decorative" or pname is None:
                continue
            path = _text(_map(iface).get("path")) or ""
            if "{" + pname + "}" not in path:
                err("decorative_parameter_not_in_path",
                    f"interface `{name}`: `{pname}` is declared decorative "
                    f"but does not appear in `{path or '(no path)'}`")

    # An operation that produces no effect has nothing to reverse. Saying `reversible` there
    # answers a different question than the one asked, and both read-only cards in this project
    # said it — the field is required and, until round 7, had no honest value for them.
    # `mutates` is the format's own word for "writes without a state change" (round 21: a card
    # for logging a set — transition null, mutates seven fields — was called read-only here).
    writes_without_transition = len(_list(fm.get("mutates"))) > 0
    if (fm.get("data_transition", False) is None
            and not writes_without_transition
            and fm.get("provenance") == "none"
            and fm.get("reversibility") == "reversible"):
        warn("reversibility_overstated",
             "read-only operation claims `reversible`; nothing was done, so nothing can be undone")

    # ── effect of a write ────────────────────────────────────────────────────
    if "data_transition" in fm and fm["data_transition"] is None:
        provenance = fm.get("provenance")
        records_only = isinstance(provenance, dict) and provenance.get("records_only") is True
        if not writes_without_transition and provenance != "none" and not records_only:
            err("write_without_effect",
                "`data_transition: null` with neither `mutates`, `provenance: none`, "
                "nor `records_only: true` — the write does not say what it changes")

    # ── cross-card references ────────────────────────────────────────────────
    if known_ids is not None:
        target = _text(_map(fm.get("reversibility")).get("reversible_via"))
        if target and target not in known_ids:
            warn("undescribed_counterpart", f"`reversible_via` points at undescribed `{target}`")
        serves = _text(_map(fm.get("serves_step")).get("operation"))
        if serves is not None and serves not in known_ids:
            warn("undescribed_counterpart", f"`serves_step` points at undescribed `{serves}`")

    return out


# ── form contracts ───────────────────────────────────────────────────────────
#
# Check 5 used to read contracts raw, and the measured failure is quiet in the worst way: a
# contract with `presnts` misspelled lost its whole "must show" section, and every line of it
# resurfaced as SOMEBODY ELSE'S warning — "element rendered but not described". The rules are
# hand-rolled with named codes so both implementations agree on WHAT is wrong.

FORM_REQUIRED = ["usedesign_form", "id", "screen", "presents"]
FORM_KEYS = {"usedesign_form", "id", "screen", "page", "entity", "maturity", "states",
             "presents", "controls", "groups", "removed"}
FORM_MATURITY = ["designed", "implemented"]
STATE_KEYS = {"data", "note"}
ELEMENT_KEYS = {"field", "field_pattern", "at_least", "shows", "when", "when_rule", "note"}
CONTROL_KEYS = {"control", "control_pattern", "at_least", "calls", "shown_when",
                "shown_when_rule", "opens", "behaviour", "placement", "note"}
GROUP_KEYS = {"group", "role", "contains", "note"}
GROUP_ROLES = ["header", "footer", "section", "table", "list", "toolbar", "menu"]
REMOVED_KEYS = {"control", "was", "verdict"}


def anchor_or_family(line: dict, literal_key: str, pattern_key: str, rule_key: str, where: str,
                     err) -> str | None:
    """One line names ONE anchor or ONE family (issue #10), never both and never neither.

    A "pattern" without a wildcard is a literal wearing the wrong key, and would silently
    match nothing the literal key would have matched.

    Round 37: one anchor may carry `at_least: 0` — it is there only sometimes — when the line says
    in words when it is. See the TypeScript twin.
    """
    literal = _text(line.get(literal_key))
    pattern = _text(line.get(pattern_key))
    if not literal and not pattern:
        err("missing_required_field", f"{where}: `{literal_key}` (or `{pattern_key}`) is absent")
    if literal and pattern:
        err("literal_and_pattern",
            f"{where}: both `{literal_key}` and `{pattern_key}` — one line names one anchor "
            "or one family, never both")
    if pattern and "*" not in pattern:
        err("pattern_without_wildcard",
            f"{where}: `{pattern}` has no `*` — a family without a wildcard is a literal; "
            f"write `{literal_key}:`")
    at_least = line.get("at_least")
    # Number.isInteger: `1.0` is the integer 1 there, `null` and `true` are not integers (1.4.3).
    integer = not isinstance(at_least, bool) and (
        isinstance(at_least, int) or isinstance(at_least, float) and at_least.is_integer())
    if "at_least" in line and (not integer or at_least < 0):
        err("malformed_at_least",
            f"{where}: `at_least` must be a non-negative integer, got `{json_schema.js_string(at_least)}`")
    zero = integer and at_least == 0
    if "at_least" in line and not pattern and not zero:
        err("malformed_at_least",
            f"{where}: `at_least` counts a family (`{pattern_key}`) — a single anchor takes only "
            "`at_least: 0`, when it is there only sometimes")
    if zero and not pattern and not _text(line.get(rule_key)):
        err("malformed_at_least",
            f"{where}: `at_least: 0` lets `{literal or ''}` be absent, and no `{rule_key}` says "
            "when it is there")
    return literal or pattern or None


# ── what a control calls, by state (round 37) ────────────────────────────────────────────────
#
# One button may call different operations: a form's «save» adds a record in one state and edits it
# in another. `calls` as a list is a chain, so the only way to say it was to describe one screen as
# two. Written as a map, `calls` says it state by state, in the names of `shown_when`; each value is
# what `calls` holds elsewhere — an id, a chain or null. See the TypeScript twin.

def chain_of(calls) -> list:
    """The operations one spelling of `calls` names, in call order: an id is a chain of one, null none."""
    if isinstance(calls, str):
        return [calls] if calls else []
    return [entry for entry in _list(calls) if isinstance(entry, str) and entry]


def call_groups(calls) -> list:
    """What a control calls, one (chain, states) per distinct chain. The states of a `calls` map that
    share a chain are one entry; the states are None when `calls` is written once for every state."""
    if not isinstance(calls, dict):
        return [(chain_of(calls), None)]
    groups: dict[tuple, list] = {}
    for state in json_schema._keys(calls):
        groups.setdefault(tuple(chain_of(calls[state])), []).append(state)
    return [(list(chain), states) for chain, states in groups.items()]


def in_states(states) -> str:
    """How a finding names the states of a group: nothing when `calls` is written once for all."""
    return f" in [{', '.join(states)}]" if states is not None else ""


def _calls_problem(calls, what: str) -> str | None:
    """What is wrong with one spelling of `calls` that is not a map, or None. `what` names it."""
    if calls is None or isinstance(calls, str):
        return None
    if not isinstance(calls, list):
        return f"{what} must be an operation id, a list of them in call order, or null"
    if len(calls) < 2:
        return (f"a {what} list names a chain of two or more operations — one is written as its id, "
                "none as null")
    if any(not isinstance(entry, str) or not entry for entry in calls):
        return f"every entry of {what} must be an operation id"
    return None


def calls_problems(calls, shown_when) -> list:
    """What is wrong with a control's `calls`, each problem on its own; a map is read by the states
    of `shown_when`."""
    if not isinstance(calls, dict):
        problem = _calls_problem(calls, "`calls`")
        return [] if problem is None else [problem]
    problems = []
    states = json_schema._keys(calls)
    if len(states) < 2:
        problems.append("a `calls` map names two or more states — a call that is the same in every "
                        "state is written as itself")
    if not isinstance(shown_when, list):
        problems.append("a `calls` map is read by the states of `shown_when`, and the line has none")
    else:
        for state in states:
            if state not in shown_when:
                problems.append(f"`calls` names the state `{state}`, which `shown_when` does not list")
        for state in shown_when:
            if isinstance(state, str) and state not in calls:
                problems.append(f"`calls` says nothing for the state `{state}` of `shown_when` — "
                                "write it, even as null")
    for state in states:
        problem = _calls_problem(calls[state], f"`calls.{state}`")
        if problem is not None:
            problems.append(problem)
    return problems


# ── the card names the screen that calls it (round 31) ─────────────────────────────────────────
# A contract's `calls` names the operation a control runs; the operation's card names, in each `ui`
# interface, the screen it is called from and the control. Read from the contract's side: a card
# naming a screen no control calls is often right. Tools 1.7.1: a screen is held to the contract only
# when the card misspelt it — another letter case, or two letters off or fewer; a name further off
# is another naming, and nothing is compared. See the TypeScript twin.

def _edit_distance(a: str, b: str) -> int:
    """Letters added, dropped or changed to turn `a` into `b`, counted by code point."""
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        nxt = [i]
        for j, cb in enumerate(b, 1):
            nxt.append(min(row[j] + 1, nxt[j - 1] + 1, row[j - 1] + (ca != cb)))
        row = nxt
    return row[-1]


def near_screen(card_screen: str, contract_screen: str) -> bool:
    """The card's screen reads as a slip for the contract's: another letter case, or two letters
    off or fewer (tools 1.7.1)."""
    return _edit_distance(card_screen.lower(), contract_screen.lower()) <= 2


def _wordish(char: str | None) -> bool:
    return char is not None and (char in "-_" or unicodedata.category(char)[0] in "LMN")


def names_anchor(prose: str, anchor: str) -> bool:
    """`anchor` stands in `prose` as a word of its own: no letter, mark, number, `-` or `_` touches it."""
    if not anchor:
        return False
    at = prose.find(anchor)
    while at != -1:
        before = prose[at - 1] if at > 0 else None
        end = at + len(anchor)
        after = prose[end] if end < len(prose) else None
        if not _wordish(before) and not _wordish(after):
            return True
        at = prose.find(anchor, at + 1)
    return False


def screen_of_card(card: dict, op: str, screen: str, control: str):
    """Does the card of `op`, which a contract's `control` on `screen` calls, describe that screen
    and name that control? Only a card that describes screens at all is held to it, and to another
    screen only when it reads as a slip for the contract's. Returns (code, reason) or None."""
    shown = [(name, _map(iface)) for name, iface in _map(card.get("interfaces")).items()
             if _map(iface).get("transport") == "ui"]
    if not shown:
        return None
    here = [(name, iface) for name, iface in shown if _text(iface.get("screen")) == screen]
    if not here:
        near = list(dict.fromkeys(s for s in (_text(iface.get("screen")) for _, iface in shown)
                                  if s and near_screen(s, screen)))
        if not near:
            return None
        which = f"the screen{'s' if len(near) > 1 else ''} " + ", ".join(f"`{s}`" for s in near)
        return "form_screen_not_in_card", f"its card describes {which}, and not `{screen}`"
    if any(names_anchor(_text(iface.get("control")) or "", control) for _, iface in here):
        return None
    where = ", ".join(f"`{name}`" for name, _ in here)
    return ("form_control_not_in_card",
            f"its card describes `{screen}` in {where}, and no `control` there names `{control}`")


def validate_form(fm: dict, filename: str = "",
                  known_forms: set[str] | None = None,
                  known_cards: set[str] | None = None,
                  cards_by_id: dict | None = None) -> list[Finding]:
    """Validate one form contract. `known_forms` enables the `opens` link warning, `known_cards`
    the `calls` one (round 29, issue #13), `cards_by_id` the screen and control one (round 31)."""
    out: list[Finding] = []

    def err(code: str, detail: str):
        out.append(Finding(code, detail))

    def warn(code: str, detail: str):
        out.append(Finding(code, detail, "warning"))

    for field in FORM_REQUIRED:
        if field not in fm:
            err("missing_required_field", f"`{field}` is absent")
    # The typo gets its own name: reported as an unknown key, `presnts` says what happened.
    for key in fm:
        if key not in FORM_KEYS:
            err("unknown_field", f"`{key}` is not part of the form contract format")

    if not _absent(fm.get("id")) and _text(fm.get("id")) is None:
        err("malformed_form_id", "`id` is not text, so it is not <area>.<object>.<name>")
    form_id = _text(fm.get("id")) or ""
    if form_id and not OPERATION_ID.match(form_id):
        err("malformed_form_id", f"`{form_id}` is not <area>.<object>.<name>")

    # `maturity: designed` marks a contract written before its screen (issue #8) — two values,
    # not the card's six: a contract has no evidence axis beyond "does the screen render".
    maturity = fm.get("maturity")
    if "maturity" in fm and maturity not in FORM_MATURITY:
        err("invalid_enum_value",
            f"maturity `{json_schema.js_string(maturity)}` is not one of {','.join(FORM_MATURITY)}")

    # `states:` maps screen states onto data states (issue #11).
    if "states" in fm:
        state_map = fm.get("states")
        if not isinstance(state_map, dict):
            err("malformed_states", "`states` must be a map of screen state → { data: <data state> }")
        else:
            for state, spec in state_map.items():
                if not isinstance(spec, dict):
                    err("missing_required_field", f"states.{state}: `data` is absent")
                    continue
                if not _text(spec.get("data")):
                    err("missing_required_field", f"states.{state}: `data` is absent")
                for key in spec:
                    if key not in STATE_KEYS:
                        err("unknown_field", f"states.{state}: `{key}` is not part of a state line")

    presents = fm.get("presents") if isinstance(fm.get("presents"), list) else []
    seen_fields: set[str] = set()
    for index, element in enumerate(presents):
        if not isinstance(element, dict):
            continue
        if not _text(element.get("shows")):
            err("missing_required_field", f"presents[{index}]: `shows` is absent")
        for key in element:
            if key not in ELEMENT_KEYS:
                err("unknown_field", f"presents[{index}]: `{key}` is not part of an element line")
        field = anchor_or_family(element, "field", "field_pattern", "when_rule", f"presents[{index}]", err)
        # The words that say an element is there only sometimes belong to a line that lets it be
        # absent; without the floor the line still requires it in every state, and the two contradict.
        if "when_rule" in element:
            floor = element.get("at_least")
            if not _text(element["when_rule"]):
                err("malformed_when_rule",
                    f"presents[{index}]: `when_rule` is empty or not text — it says in words when the "
                    "element is there")
            elif _text(element.get("field")) and (isinstance(floor, bool) or floor != 0):
                err("malformed_when_rule",
                    f"presents[{index}]: `when_rule` says `{element['field']}` is there only "
                    "sometimes, and without `at_least: 0` the line requires it")
        if field:
            if field in seen_fields:
                err("duplicate_element", f"`{field}` appears more than once in presents")
            seen_fields.add(field)

    controls = fm.get("controls") if isinstance(fm.get("controls"), list) else []
    seen_controls: set[str] = set()
    for index, control in enumerate(controls):
        if not isinstance(control, dict):
            continue
        for key in control:
            if key not in CONTROL_KEYS:
                err("unknown_field", f"controls[{index}]: `{key}` is not part of a control line")
        name = anchor_or_family(control, "control", "control_pattern", "shown_when_rule",
                                f"controls[{index}]", err)
        if name:
            if name in seen_controls:
                err("duplicate_control", f"`{name}` appears more than once in controls")
            seen_controls.add(name)
        opens = _text(control.get("opens"))
        if opens and known_forms is not None and opens not in known_forms:
            warn("undescribed_form",
                 f"control `{name or ''}` opens `{opens}`, which no contract in this set describes")
        # `calls` names the operation a control runs, or null for local behaviour — and since
        # round 27 the chain it runs, in call order: a draft's «save as plan» renames it, then
        # publishes it. A list of one is a string wearing brackets (the round 18 reason for
        # `from`); an empty list says nothing that `null` would not; an entry that is not an id
        # names no card at all. Round 37: or a map of screen state → one of these, for a control
        # that calls different operations in different states.
        calls = control.get("calls")
        for problem in calls_problems(calls, control.get("shown_when")):
            err("malformed_calls", f"controls[{index}]: {problem}")
        # Round 29 (issue #13): with cards in the validated set, every operation `calls` names is
        # looked up among them — the `opens` ↔ contracts cross-check, one kind over. `None` (no
        # cards in the set) switches it off. See the TypeScript twin.
        for chain, states in call_groups(calls) if known_cards is not None else []:
            # Round 31: the card that is there describes this screen and names this control — a
            # control named as one anchor; a family (`control_pattern`) has no one name to write.
            screen = _text(fm.get("screen"))
            literal = _text(control.get("control"))
            compared = bool(screen and literal and cards_by_id is not None)
            for step, op in enumerate(chain):
                where = (f" (step {step + 1} of {len(chain)})" if len(chain) > 1 else "") + in_states(states)
                if op not in known_cards:
                    warn("form_calls_undescribed",
                         f"control `{name or ''}` calls `{op}`{where}, which no card in this set describes")
                    continue
                card = cards_by_id.get(op) if compared else None
                found = screen_of_card(card, op, screen, literal) if card is not None else None
                if found:
                    warn(found[0], f"control `{literal}` calls `{op}`{where}: {found[1]}")

    # ── groups ───────────────────────────────────────────────────────────────
    # Grouping by purpose: headers, footers, tables, and which controls sit where. Array order
    # IS the group order. Membership is authored, not yet verified — the inventory records
    # anchors flat — but a group naming a member the contract itself does not declare is wrong
    # today, by the contract's own text, and needs no inventory to prove it.
    members = seen_fields | seen_controls
    seen_groups: set[str] = set()
    claimed: dict[str, str] = {}
    groups = fm.get("groups") if isinstance(fm.get("groups"), list) else []
    for index, group in enumerate(groups):
        if not isinstance(group, dict):
            continue
        for required in ("group", "role", "contains"):
            if _absent(group.get(required)):
                err("missing_required_field", f"groups[{index}]: `{required}` is absent")
        for key in group:
            if key not in GROUP_KEYS:
                err("unknown_field", f"groups[{index}]: `{key}` is not part of a group line")
        name = _text(group.get("group"))
        if name:
            if name in seen_groups:
                err("duplicate_group", f"`{name}` appears more than once in groups")
            seen_groups.add(name)
        role = group.get("role")
        if not _absent(role) and role not in GROUP_ROLES:
            err("invalid_enum_value", f"groups[{index}]: role `{json_schema.js_string(role)}` is not one of "
                f"{','.join(GROUP_ROLES)}")
        for member in _list(group.get("contains")):
            if not isinstance(member, str):
                continue
            if member not in members:
                err("unknown_group_member",
                    f"group `{name or ''}` contains `{member}`, which no element or control declares")
            already = claimed.get(member)
            if already and already != name:
                err("element_in_two_groups",
                    f"`{member}` sits in `{already}` and `{name or ''}` — an element renders in one place")
            if name:
                claimed[member] = name

    # One document both requiring and forbidding a control is not incompleteness — it is the
    # contract disagreeing with itself, and no amount of code can satisfy it.
    removed = fm.get("removed") if isinstance(fm.get("removed"), list) else []
    for index, entry in enumerate(removed):
        if not isinstance(entry, dict):
            continue
        if not _text(entry.get("control")):
            err("missing_required_field", f"removed[{index}]: `control` is absent")
        for key in entry:
            if key not in REMOVED_KEYS:
                err("unknown_field", f"removed[{index}]: `{key}` is not part of a removed line")
        name = _text(entry.get("control"))
        if name and name in seen_controls:
            err("removed_also_required",
                f"`{name}` is listed in controls and in removed — "
                "the contract both requires and forbids it")

    return out


def collect(paths: list[str]) -> list[str]:
    return _once(collect_keyed(paths))


def collect_keyed(paths: list[str]) -> dict[str, str]:
    """The cards and contracts under the given files or directories, each with its real path."""
    keyed: dict[str, str] = {}
    for path in paths:
        if os.path.isdir(path):
            # Both document kinds, deliberately: `validate forms/` used to collect nothing and
            # print "0 card(s): 0 error(s)" — a green verdict on a directory it had not read.
            for pattern in ("**/*.op.md", "**/*.contract.md"):
                for found, real in _expand(path, pattern).items():
                    keyed.setdefault(found, real)
        else:
            keyed.setdefault(path, real_of(path))
    return keyed


def once_per_file(paths: list[str]) -> list[str]:
    """Paths in order, each file once however many links or patterns lead to it (1.4.2).

    A loop of links gave the same card here once per level of glob's walk, and twice in the
    TypeScript twin; the counts disagreed. See the TypeScript twin.
    """
    return _once({path: real_of(path) for path in paths})


def utf16_order(text: str) -> bytes:
    """A sort key that orders strings as JavaScript's sort does — by UTF-16 units, where a character
    outside the BMP comes before U+E000…U+FFFF; Python orders by code point (1.4.3)."""
    return text.encode("utf-16-be", "surrogatepass")


def _once(keyed: dict[str, str]) -> list[str]:
    """Paths in order, each real path once — the first path in that order stands for it."""
    seen: set[str] = set()
    out = []
    for path in sorted(keyed, key=utf16_order):
        if keyed[path] in seen:
            continue
        seen.add(keyed[path])
        out.append(path)
    return out


def is_usedesign_config(path: str, fm) -> bool:
    """A named file that is a usedesign config, not a card (issue #14) — plain or fenced."""
    if isinstance(fm, dict) and "usedesign_config" in fm:
        return True
    try:
        # The whole file, as the twin reads it: a byte-order mark is the parser's business there.
        with open(path, encoding="utf-8", errors="replace", newline="") as handle:
            parsed = yaml12.load(handle.read())
    except Exception:
        return False
    return isinstance(parsed, dict) and "usedesign_config" in parsed


def read_front(path: str):
    """The front matter of a file `validate` was given, or why there is none (round 29, issue #14).

    A card or contract whose front matter cannot be read carries none of the required keys (§8),
    so it is reported with its cause, never skipped. See the TypeScript twin.
    """
    # 1.4.2: a file that cannot be opened is named as such, with its cause — not a traceback.
    why = why_unreadable(path)
    if why:
        return None, f"cannot be read — {why}"
    try:
        fm = front_matter(path)
    except yaml12.YAMLError as e:
        return None, f"front matter is not valid YAML — {yaml12.first_line(e)}"
    except OSError as e:
        return None, f"cannot be read — {cause_of(e)}"
    if isinstance(fm, list):
        return None, "front matter is a list — a card's fields are a mapping"
    if not isinstance(fm, dict):
        return None, ("no front matter — the file must open with a `---` line, carry its fields, "
                      "and close them with a second `---` line")
    return fm, ""


def run_files(paths: list[str], with_schema: bool = True) -> int:
    # Round 29 (issue #14): a path that exists and yields nothing to validate is refused, as a
    # missing path is (exit 2). See the TypeScript twin.
    refusals = []
    # Each directory is collected once (1.4.3): the refusal and the run below collected it twice.
    collected: dict[str, dict[str, str]] = {}
    for path in paths:
        if not os.path.exists(path):
            refusals.append(f"`{path}`: no such file or directory")
        elif os.path.isdir(path):
            collected[path] = collect_keyed([path])
            if not collected[path]:
                refusals.append(f"`{path}` holds no card (*.op.md) and no form contract "
                                "(*.contract.md) — nothing to validate")
        elif not re.search(r"\.(op|contract)\.md$", path):
            fm, problem = read_front(path)
            if problem.startswith("cannot be read"):
                refusals.append(f"`{path}` {problem}")
            elif is_usedesign_config(path, fm):
                refusals.append(f"`{path}` is a usedesign config — `usedesign check {path}` reads "
                                "it; `validate` takes cards, form contracts or their directories")
            elif fm is None:
                refusals.append(f"`{path}` has no front matter — it is neither a card nor a form "
                                "contract")
    if refusals:
        for refusal in refusals:
            print(f"validate.py: {refusal}", file=sys.stderr)
        return 2
    keyed: dict[str, str] = {}
    for path in paths:
        for found, real in (collected[path] if path in collected else collect_keyed([path])).items():
            keyed.setdefault(found, real)
    files = _once(keyed)
    cards: list = []
    forms: list = []
    # A card or contract file without front matter used to vanish from the count; it is counted
    # and named now, with its cause.
    unreadable = []
    for path in files:
        fm, problem = read_front(path)
        if fm is not None:
            (forms if is_contract(fm) else cards).append((path, fm))
        else:
            unreadable.append((path, problem))
    # One id, one document (1.4.3). Kept by id, the second file of an id replaced the first, and
    # one card left the run without a word — `2 card(s)` for three files. Which of the two the
    # others point at cannot be told, so the run stops and names both. See the TypeScript twin.
    twins = []
    for documents in (cards, forms):
        first: dict[str, str] = {}
        for path, fm in documents:
            doc_id = fm.get("id")
            if not isinstance(doc_id, str) or not doc_id:
                continue
            if doc_id in first:
                twins.append(f"`{first[doc_id]}` and `{path}` carry the same id `{doc_id}` — an id "
                             "names one document, and the others point at it by that id")
            else:
                first[doc_id] = path
    if twins:
        for twin in twins:
            print(f"validate.py: {twin}", file=sys.stderr)
        return 2
    unreadable_forms = sum(1 for path, _ in unreadable if path.endswith(".contract.md"))
    known = {fm["id"] for _, fm in cards if isinstance(fm.get("id"), str)}
    known_forms = {fm["id"] for _, fm in forms if isinstance(fm.get("id"), str)}
    cards_by_id = {fm["id"]: fm for _, fm in cards if isinstance(fm.get("id"), str)}

    def in_order(documents: list) -> list:
        # By id as JavaScript writes it, then by path, both in the twin's order.
        return sorted(documents, key=lambda doc: (
            utf16_order(json_schema.js_string(doc[1]["id"]) if "id" in doc[1] else "undefined"),
            utf16_order(doc[0])))

    errors = warnings = 0

    def show(path: str, findings: list[Finding]):
        nonlocal errors, warnings
        for finding in findings:
            marker = "ERROR  " if finding.severity == "error" else "warning"
            print(f"  {marker}  {os.path.basename(path)}: {finding}")
            errors += finding.severity == "error"
            warnings += finding.severity == "warning"

    # What the cards silenced on purpose (round 35): outcomes declared unreachable and groups
    # declared shown alike are compared with nothing, so they are counted here — a number, not
    # prose. The line is printed only when there is something to count, so a run without them
    # prints what 1.10 did. Round 36 adds the outcomes a screen stays silent about on purpose, as a
    # third number printed only when it is not zero, so a run without `silent` prints what 1.11 did.
    declared = Declared()
    for path, problem in unreadable:
        show(path, [Finding("missing_required_field", problem)])
    for path, fm in in_order(cards):
        show(path, (schema_findings(path) if with_schema else [])
             + validate(fm, os.path.basename(path), known, declared) + source_findings(path))
    for path, fm in in_order(forms):
        show(path, (schema_findings(path, form=True) if with_schema else [])
             + validate_form(fm, os.path.basename(path), known_forms, known if cards else None,
                             cards_by_id if cards else None) + source_findings(path))
    if declared.unreachable or declared.shown_alike or declared.silent:
        silent = f", {declared.silent} outcome(s) kept silent on purpose" if declared.silent else ""
        print(f"\ndeclared: {declared.unreachable} outcome(s) unreachable from their screen, "
              f"{declared.shown_alike} group(s) shown alike on purpose{silent}")
    print(f"\n{len(cards) + len(unreadable) - unreadable_forms} card(s), "
          f"{len(forms) + unreadable_forms} form contract(s): {errors} error(s), {warnings} warning(s)")
    return 1 if errors else 0


def run_conformance(with_schema: bool = True) -> int:
    with open(os.path.join(CORPUS, "manifest.yaml"), encoding="utf-8", newline="") as handle:
        manifest = yaml12.load(handle.read())
    passed = failed = 0

    for case in manifest["cases"]:
        path = os.path.join(CORPUS, "cases", *case["file"].split("/"))
        fm = front_matter(path)
        if not fm:
            findings = [Finding("missing_required_field", "no front matter")]
        elif is_contract(fm):
            findings = (schema_findings(path, form=True) if with_schema else []) + validate_form(fm, os.path.basename(path)) + source_findings(path)
        else:
            findings = (schema_findings(path) if with_schema else []) + validate(fm, os.path.basename(path)) + source_findings(path)
        errors = [f for f in findings if f.severity == "error"]
        verdict = "invalid" if errors else "valid"
        codes = sorted({f.code for f in errors})

        warned = sorted({f.code for f in findings if f.severity == "warning"})

        problems = []
        if verdict != case["expect"]:
            problems.append(f"expected {case['expect']}, got {verdict}")
        for code in case.get("codes", []):
            if code not in codes:
                problems.append(f"missing code `{code}`")
        # Warnings are part of the contract too: a rule that only warns is still a rule two
        # implementations must agree about.
        for code in case.get("warnings", []):
            if code not in warned:
                problems.append(f"missing warning `{code}`")
        # And their absence (round 28): a rule that must stay quiet on a case is a rule too, and
        # `warnings:` alone could never tell a guard from a case that forgot to list a warning.
        for code in case.get("absent_warnings", []):
            if code in warned:
                problems.append(f"unexpected warning `{code}`")
        # And what a warning names: a code alone cannot tell the right group of outcomes from a
        # wrong one, so a case may also give text that one reported warning must contain.
        details = [f.detail for f in findings if f.severity == "warning"]
        for text in case.get("warning_messages", []):
            if not any(text in detail for detail in details):
                problems.append(f'no warning says "{text}"')

        if problems:
            failed += 1
            print(f"  FAIL  {case['file']}")
            for problem in problems:
                print(f"          {problem}")
            if codes:
                print(f"          reported: {', '.join(codes)}")
        else:
            passed += 1
            print(f"  ok    {case['file']}" + (f"  [{', '.join(codes)}]" if codes else ""))

    print(f"\nconformance: {passed} passed, {failed} failed")
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate Operation Cards.")
    parser.add_argument("paths", nargs="*", help="card files or directories")
    parser.add_argument("--conformance", action="store_true", help="run the conformance corpus")
    parser.add_argument("--no-schema", action="store_true", help="skip the JSON Schema, keep the rules")
    args = parser.parse_args()

    if args.conformance:
        return run_conformance(not args.no_schema)
    if not args.paths:
        parser.print_help()
        return 2
    return run_files(args.paths, not args.no_schema)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except CannotRead as stop:
        print(f"validate.py: {stop}", file=sys.stderr)
        sys.exit(2)
