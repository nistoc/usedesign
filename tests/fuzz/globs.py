#!/usr/bin/env python3
"""Expand random patterns over random trees in both implementations and compare the files found.

`cards`, `forms` and the paths of evidence are patterns (SPEC §7), and each implementation walks
the tree by code of its own. The names and the patterns below are the awkward ones: a dot in
front, brackets that are plain characters, `**` next to a name, one letter against `?`.

The tree and the patterns come from the seed alone, and the seed is printed, so a difference
found once can be asked for again.

Usage (build impl/typescript first: npm ci && npm run build):
    python tests/fuzz/globs.py                 seeds 1 to 20
    python tests/fuzz/globs.py --seed 7        seed 7 only
    python tests/fuzz/globs.py --seed 100 --count 50
"""
from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CORE = os.path.join(ROOT, "impl", "typescript", "dist", "core.js")

FOLDERS = ["a", "b", "ab", ".h", "x", "a.b", "[ab]", "a+b"]
FILES = ["a.op.md", "b.op.md", ".d.op.md", "x.md", "ab.op.md", "a", "b", ".h", "a.b.md"]
SEGMENTS = ["a", "b", "ab", "*", "**", "?", "a*", "*b", "*.op.md", ".h", ".*", "[ab]", "a?", "x", "*.md", "a.b", "a+b", "?*", "*?"]
PATTERNS = 400

ASK_TS = """
import { relative } from "node:path";
import { pathToFileURL } from "node:url";
const { core, base, patterns } = JSON.parse(await new Response(process.stdin).text());
const { expandGlob } = await import(pathToFileURL(core).href);
const found = {};
for (const p of patterns) {
  try { found[p] = expandGlob(base, p).map((f) => relative(base, f).replaceAll("\\\\", "/")); }
  catch (e) { found[p] = `raised: ${e.message}`; }
}
process.stdout.write(JSON.stringify(found));
"""
ASK_PY = """
import json, os, sys
asked = json.load(sys.stdin)
sys.path.insert(0, asked["impl"])
import validate
found = {}
for p in asked["patterns"]:
    try:
        found[p] = [os.path.relpath(f, asked["base"]).replace(os.sep, "/") for f in validate.expand_glob(asked["base"], p)]
    except Exception as e:
        found[p] = f"raised: {e}"
json.dump(found, sys.stdout)
"""


def grow(rnd: random.Random, where: str, depth: int = 0) -> list[list[str]]:
    """Files and folders under `where`; the path of every file as its segments."""
    files = []
    taken = rnd.sample(FILES, rnd.randint(1, 5))
    for name in taken:
        with open(os.path.join(where, name), "w", encoding="utf-8") as f:
            f.write("x")
        files.append([name])
    if depth < 3:
        for name in rnd.sample(FOLDERS, rnd.randint(0, 4)):
            if name not in taken:
                os.mkdir(os.path.join(where, name))
                files += [[name, *rest] for rest in grow(rnd, os.path.join(where, name), depth + 1)]
    return files


def pattern(rnd: random.Random, files: list[list[str]]) -> str:
    """One in four is made of anything; the rest start from a file of the tree, so that they find something."""
    if rnd.random() < 0.25:
        return "/".join(rnd.choice(SEGMENTS) for _ in range(rnd.randint(1, 5)))
    said = []
    for name in rnd.choice(files):
        chance = rnd.random()
        if chance < 0.25:
            said.append("*")
        elif chance < 0.35:
            said.append("**")
        elif chance < 0.55 and len(name) > 1:
            i = rnd.randrange(len(name))
            said.append(name[:i] + "?" + name[i + 1:])
        elif chance < 0.65:
            said.append("*" + name[-3:])
        elif chance < 0.72:
            said.append(name[:2] + "*")
        else:
            said.append(name)
    return "/".join(said)


def ask(command: list[str], question: dict[str, object]) -> dict[str, object]:
    done = subprocess.run(command, input=json.dumps(question).encode("utf-8"), capture_output=True, timeout=300)
    if done.returncode:
        raise SystemExit(f"{command[0]} failed (exit {done.returncode}):\n{done.stderr.decode('utf-8', 'replace')[-2000:]}")
    return json.loads(done.stdout.decode("utf-8"))


def differing(seed: int) -> tuple[int, int]:
    """How many patterns the two expand differently, and how many files the patterns found at all."""
    rnd = random.Random(seed)
    base = tempfile.mkdtemp(prefix="usedesign-globs-")
    try:
        files = grow(rnd, base)
        patterns: list[str] = []
        while len(patterns) < PATTERNS:
            patterns.append(pattern(rnd, files))
        patterns = sorted(set(patterns))
        ts = ask(["node", "--input-type=module", "-e", ASK_TS], {"core": CORE, "base": base, "patterns": patterns})
        py = ask([sys.executable, "-c", ASK_PY], {"impl": os.path.join(ROOT, "impl", "python"), "base": base, "patterns": patterns})
    finally:
        shutil.rmtree(base, ignore_errors=True)
    # An error both raise is still an error: no pattern of names, `*`, `?` and `**` may raise one.
    bad = [p for p in patterns if ts[p] != py[p] or isinstance(ts[p], str)]
    for p in bad[:8]:
        print(f"\nseed {seed}, pattern {p!r}\n  TypeScript: {ts[p]}\n  Python:     {py[p]}")
    if len(bad) > 8:
        print(f"\nseed {seed}: {len(bad) - 8} more")
    return len(bad), sum(len(found) for found in ts.values() if isinstance(found, list))


def main() -> int:
    parser = argparse.ArgumentParser(description="Expand random patterns over random trees in both implementations.")
    parser.add_argument("--seed", type=int, help="the first seed (1)")
    parser.add_argument("--count", type=int, help="how many seeds in a row (20, or 1 when --seed is given)")
    args = parser.parse_args()
    if not os.path.exists(CORE):
        parser.error("impl/typescript is not built: npm ci && npm run build in impl/typescript")
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a Windows console may be of another code page

    first = 1 if args.seed is None else args.seed
    count = args.count or (20 if args.seed is None else 1)
    bad = found = 0
    for seed in range(first, first + count):
        differ, files = differing(seed)
        bad, found = bad + differ, found + files
    print(f"seeds {first} to {first + count - 1}: {found} files found, {bad} patterns expanded differently")
    if not found:
        print("nothing was found by any pattern: the comparison compared nothing")
        return 2
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
