#!/usr/bin/env python3
"""Spoil one field of a document at a time and ask both implementations about it.

The conformance corpus holds the mistakes somebody has thought of. This script holds the ones
nobody has: it takes a small repository that both implementations accept, replaces one field of
one document with a value of another YAML type — or deletes the field — and compares what the
TypeScript reference and the Python prototype say about the result, line for line. It walks every
field of the documents below, so nothing here is random and every run asks the same questions.

A case fails when the two exit codes or the two outputs differ, and when either of them crashes.

Usage (build impl/typescript first: npm ci && npm run build):
    python tests/fuzz/fields.py                     the cards, the form and the config: some 6000 cases, better left to CI
    python tests/fuzz/fields.py card config         the named documents only
    python tests/fuzz/fields.py routes              an inventory: asked only when named, see NOT_YET
    python tests/fuzz/fields.py --sample 100        a hundred cases picked with --seed (1 unless given)
    python tests/fuzz/fields.py card --only quota   the cases whose path holds the text
"""
from __future__ import annotations

import argparse
import concurrent.futures
import copy
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any, Iterator

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TS = ["node", os.path.join(ROOT, "impl", "typescript", "dist", "cli.js")]
PY_VALIDATE = [sys.executable, os.path.join(ROOT, "impl", "python", "validate.py")]
PY_CHECK = [sys.executable, os.path.join(ROOT, "impl", "python", "check.py")]

FINISH = {
    "id": "sample.session.finish",
    "title": "Finish the session",
    "scenario": "sample.flow",
    "actors": ["athlete"],
    "maturity": "in_production",
    "maturity_evidence": {
        "implemented": "src/Endpoint.ts:1 + src/x.ts",
        "tested": "1 test",
        "deployed": {"env": "production", "since": "2026-02-03"},
    },
    "data_transition": {"from": ["active", "paused"], "to": "finished"},
    "mutates": ["session.state"],
    "since": {"release": "1.0", "note": "the first one"},
    "concurrency": {"mode": "none_by_design", "rationale": "One athlete", "source": "docs/design.md:1"},
    "steps": [
        {
            "id": "s1-commit",
            "text": "Totals are written",
            "source": "src/Endpoint.ts:1",
            "rationale": "One write",
            "on_violation": {"error": "precondition_failed", "http": 412, "payload": ["current"]},
            "short_circuit": {
                "when": "the same key came before",
                "returns": "the stored answer",
                "runs_again": ["s2-notify"],
                "binds": ["sender"],
                "unbound": ["body"],
                "on_unbound": "422",
            },
        },
        {"id": "s2-notify", "text": "Watchers are told", "emits_notice": "session.finished"},
        {"id": "s3-answer", "text": "The totals are answered"},
    ],
    "interfaces": {
        "rest": {
            "transport": "http_rest",
            "method": "POST",
            "path": "/session/{id}:finish",
            "responses": [200, 412],
            "headers_required": ["If-Match"],
            "covers_steps": ["s1-commit"],
            "parameters": [{"name": "id", "handling": "decorative", "note": "n"}],
            "dispatch": {"by": "kind", "value": "finish"},
        },
        "ui": {
            "transport": "ui",
            "screen": "SessionPanel",
            "control": "finish, resume",
            "covers_steps": ["s1-commit"],
            "covers_outcomes": {
                "precondition_failed": {"shows": "Try again later please", "where": "footer", "note": "nothing was saved"},
                "done": [{"shows": "All done now", "where": "footer"}, {"shows": "Good work today", "where": "header"}],
                "partly_done": {"silent": "the panel shows the numbers that were saved"},
                "too_late": {"shows": "Try again later please", "where": "footer"},
                "finished": "the totals of the session",
            },
            "before": {"shows": "Saving the session", "where": "footer"},
            "same_line": [{"outcomes": ["precondition_failed", "too_late"], "reason": "the same thing is to be done"}],
        },
    },
    "outcomes": [
        {"id": "done", "means": "Everything is written", "http": 200, "carries": ["totals"], "rationale": "r"},
        {"id": "partly_done", "means": "Some of it is written", "http": 200},
        {"id": "too_late", "means": "Somebody was first", "http": 412},
    ],
    "tests": [{"id": "t1", "covers": ["s1-commit"], "level": "unit"}, {"id": "t2", "covers": "s3-answer", "level": "ui"}],
    "coverage_gaps": [{"step": "s2-notify", "gap": "no host", "kind": "unwritten"}],
    "variant_of": {"card": "sample.session.read", "inherits": ["s1-commit"], "shared": "src/x.ts"},
    "data": {
        "entities": ["session"],
        "fields_touched": ["session.state"],
        "storage": [{"store": "sessions", "keyed_by": ["id"], "via_index": "by_user", "note": "n"}],
    },
    "provenance": "none",
    "reversibility": "reversible",
}

# The sections the first card has no use for.
IMPORT = {
    "id": "sample.session.import",
    "title": "Import sessions",
    "scenario": "sample.flow",
    "serves_step": {"operation": "sample.session.finish", "step": "s1-commit", "purpose": "fills the totals"},
    "actors": ["service"],
    "maturity": "tested",
    "maturity_evidence": {"implemented": "src/x.ts", "tested": "1 test"},
    "data_transition": {"from": "active", "to": ["finished", "paused"], "determined_by": "the file"},
    "mutates": ["session.state"],
    "concurrency": {
        "mode": "idempotency_by_formula",
        "rationale": "r",
        "formula": "sender + key",
        "on_duplicate": {"answer": "the stored one"},
        "source": "src/x.ts",
    },
    "quota": {
        "scheme": "token bucket",
        "categories": {"import": {"bucket": 5, "window_min": 1.5}},
        "applies_to": "sender",
        "on_exceeded": {"error": "rate_limited"},
        "storage": "memory",
    },
    "async_execution": {
        "job_states": ["queued", "finished"],
        "terminal": ["finished"],
        "worker": "importer",
        "observe_via": "GET /session/{id}",
        "cancel_via": "none",
        "s2s_dependency": {"service": "files", "purpose": "reads the file", "failure_mode": "retried"},
    },
    "steps": [
        {"id": "s1-read", "text": "The file is read", "on_violation": {"error": "bad_file", "jsonrpc_code": -32602}},
        {"id": "s2-write", "text": "The sessions are written"},
    ],
    "interfaces": {
        "tool": {
            "transport": "json_rpc",
            "tool": "import_sessions",
            "contract_version": "1",
            "scope_required": "sessions:write",
            "actors": ["service"],
            "source": "src/x.ts",
            "covers_steps": ["s1-read", "s2-write"],
            "note": "n",
        },
        "window": {"transport": "ipc", "command": "sessions:import"},
    },
    "outcomes": [
        {"id": "written", "means": "All of them are written"},
        {"id": "needs_answer", "means": "The file names two athletes"},
    ],
    "continuation": {
        "after": "needs_answer",
        "resumed_by": "human",
        "carries": "the athlete",
        "same_operation": True,
        "rationale": "r",
    },
    "per_item": {
        "applies_to": "each session",
        "independent": True,
        "reported_in": "results[]",
        "failures": [{"code": "bad_item", "means": "The session has no date"}],
        "rationale": "r",
    },
    "tests": [{"id": "t1", "covers": ["s1-read", "s2-write"], "level": "unit"}],
    "data": {"entities": ["session"]},
    "provenance": {"activity_kind": "import", "records_only": True, "attributed_to": "service", "on_failure": "none"},
    "reversibility": {"reversible_via": "sample.session.finish", "note": "n"},
    "sensitivity": {
        "response_contains_secret": False,
        "disclosure": "never",
        "storage": "none",
        "logging_rule": "no names",
    },
    "consumer_boundary": {"owner": "files", "our_role": "reader", "adr": "docs/design.md"},
    "taxonomy_refs": ["sessions"],
    "adr": ["docs/design.md"],
}

READ = {
    "id": "sample.session.read",
    "title": "Read the session",
    "scenario": "sample.flow",
    "actors": ["athlete"],
    "maturity": "tested",
    "maturity_evidence": {"implemented": "src/x.ts", "tested": "1 test"},
    "data_transition": None,
    "concurrency": {"mode": "none_by_design", "rationale": "r", "source": "docs/design.md:1"},
    "steps": [{"id": "s1-commit", "text": "t"}],
    "interfaces": {"rest": {"transport": "http_rest", "method": "GET", "path": "/session/{id}"}},
    "tests": [{"id": "t1", "covers": ["s1-commit"], "level": "unit"}],
    "data": {"entities": ["session"]},
    "provenance": "none",
    "reversibility": "not_applicable",
}

FORM = {
    "usedesign_form": 1,
    "id": "sample.session.panel",
    "screen": "SessionPanel",
    "page": "/session",
    "entity": "session",
    "maturity": "implemented",
    "states": {"idle": {"data": "active", "note": "n"}, "busy": {"data": "paused"}},
    "presents": [
        {"field": "session-status", "shows": "whether the session runs", "when": ["idle", "busy"], "note": "n"},
        {"field": "session-hint", "shows": "a hint", "when": ["idle"], "when_rule": "until it is closed", "at_least": 0},
        {"field_pattern": "tab-*", "shows": "tabs", "at_least": 1},
    ],
    "controls": [
        {
            "control": "finish",
            "calls": "sample.session.finish",
            "shown_when": ["idle", "busy"],
            "opens": "sample.session.panel",
            "behaviour": "asks first",
            "placement": "footer",
            "note": "n",
        },
        {
            "control": "resume",
            "calls": {"idle": "sample.session.finish", "busy": "sample.session.read"},
            "shown_when": ["idle", "busy"],
            "shown_when_rule": "when it was paused",
        },
        {"control_pattern": "row-*", "at_least": 1, "calls": ["sample.session.finish", "sample.session.read"]},
    ],
    "groups": [{"group": "header", "role": "header", "contains": ["session-status", "finish"], "note": "n"}],
    "removed": [{"control": "old", "was": "x", "verdict": "y"}],
}

CONFIG = {
    "usedesign_config": 1,
    "checks": [1, 2, 3, 4, 5, 6],
    "cards": ["cards/*.op.md"],
    "forms": ["forms/*.contract.md"],
    "inventory": "routes.json",
    "form_inventory": "form-inventory.json",
    "storage_inventory": "storage.json",
    "test_report": "report.xml",
    "code_root": "code",
    "evidence_horizon_days": 36500,
    "uncontracted_screens": "warning",
    "calls_mismatch": "error",
    "no_screen": [
        {"operation": "sample.session.import", "reason": "a service calls it"},
        {"operation": "sample.session.read", "reason": "other services call it"},
    ],
    "exclude": [{"path": "/health", "method": "GET", "reason": "not an operation"}],
}

FORM_INVENTORY = {
    "usedesign_form_inventory": 1,
    "produced_by": "tests/fuzz",
    "forms": [
        {
            "screen": "SessionPanel",
            "states": [
                {
                    "state": "idle",
                    "fields": ["session-status", "session-hint", "tab-a"],
                    "controls": ["finish", "resume", "row-1"],
                    "within": {"session-status": ["header"], "finish": ["header"]},
                    "calls": {"finish": ["sample.session.finish"]},
                },
                {
                    "state": "busy",
                    "fields": ["session-status", "tab-b"],
                    "controls": ["finish", "resume", "row-2"],
                    "within": {"session-status": ["header"], "finish": ["header"]},
                },
            ],
        }
    ],
}
ROUTES = {
    "usedesign_inventory": 1,
    "produced_by": "tests/fuzz",
    "produced_at": "2026-01-01T00:00:00Z",
    "routes": [
        {"method": "POST", "path": "/session/:id:finish", "source": "a.ts"},
        {"method": "GET", "path": "/session/:id"},
        {"method": "GET", "path": "/health"},
        {"method": "IPC", "path": "sessions:import"},
    ],
}
STORAGE = {
    "usedesign_storage_inventory": 1,
    "produced_by": "tests/fuzz",
    "environment": "test",
    "stores": [
        {"name": "sessions", "keyed_by": ["id"], "indexes": [{"name": "by_user", "keyed_by": ["user"]}], "source": "a.ts"}
    ],
}
REPORT = '<testsuite><testcase classname="c" name="t1"/><testcase classname="c" name="t2"/></testsuite>'

# name on the command line → (file in the repository, the document, whether `validate` reads it)
DOCUMENTS: dict[str, tuple[str, dict[str, Any], bool]] = {
    "card": ("cards/sample.session.finish.op.md", FINISH, True),
    "card-more": ("cards/sample.session.import.op.md", IMPORT, True),
    "form": ("forms/sample.session.panel.contract.md", FORM, True),
    "config": ("usedesign.config.yaml", CONFIG, False),
    "form-inventory": ("form-inventory.json", FORM_INVENTORY, False),
    "routes": ("routes.json", ROUTES, False),
    "storage": ("storage.json", STORAGE, False),
}
# Neither implementation checks the shape of an inventory before it reads one, so a spoiled inventory
# ends in a crash or in two different texts: 519 of 952 cases in 1.14.0. Until they do, a run that
# asked about them would fail every time and hide what is new; they are asked only when named.
NOT_YET = ("form-inventory", "routes", "storage")
REPOSITORY = {path: document for path, document, _ in DOCUMENTS.values()}
REPOSITORY["cards/sample.session.read.op.md"] = READ

DELETED = object()
VALUES: list[Any] = [
    None, 0, 5, -1, 1.5, True, "", "x", "2026-01-01",
    [], [1], ["x"], [["a"]], [{"a": 1}], {}, {"a": 1}, DELETED,
]


def text_of(path: str, document: Any) -> str:
    """JSON is YAML, so one writer serves every file."""
    body = json.dumps(document, indent=1, ensure_ascii=False)
    return f"---\n{body}\n---\nbody\n" if path.endswith(".md") else body + "\n"


def write_repository(where: str, spoiled: dict[str, Any]) -> None:
    for folder in ("cards", "forms", "code/src", "code/docs"):
        os.makedirs(os.path.join(where, folder))
    files = {path: text_of(path, spoiled.get(path, document)) for path, document in REPOSITORY.items()}
    files.update({"report.xml": REPORT, "code/src/x.ts": "x\n", "code/src/Endpoint.ts": "x\n", "code/docs/design.md": "x\n"})
    for path, text in files.items():
        with open(os.path.join(where, path), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)


Answer = tuple[int, str, str]


def ask(command: list[str], cwd: str) -> Answer:
    try:
        done = subprocess.run(command, cwd=cwd, capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return -1, "", "no answer in 120 seconds"
    out, err = (b.decode("utf-8", "replace").replace("\r\n", "\n") for b in (done.stdout, done.stderr))
    # Each names itself in front of a refusal, and that is the one thing they may say differently.
    return done.returncode, *(re.sub(r"^(usedesign( validate| check)?|validate\.py|check\.py):", "<tool>:", t, flags=re.M) for t in (out, err))


CRASH = re.compile(r"Traceback \(most recent call last\)|\n    at .+:\d+|Cannot (read|set) propert|is not (a function|iterable)")


def crash_of(answer: Answer) -> str | None:
    code, out, err = answer
    if CRASH.search(out + "\n" + err) or code not in (0, 1, 2):
        return (err.strip() or out.strip() or f"exit {code}").splitlines()[-1][:200]
    return None


def compare(ts: Answer, py: Answer) -> str | None:
    """What is wrong with the pair, in one paragraph; None — they agree and neither crashed."""
    for name, answer in (("TypeScript", ts), ("Python", py)):
        if crash := crash_of(answer):
            return f"  {name} crashed: {crash}"
    if ts[0] != py[0]:
        return f"  exit codes differ: TypeScript {ts[0]}, Python {py[0]}\n" + first_difference(ts, py)
    # A refusal (exit 2) is told on the error stream; anything else there is the runtime's own notice.
    if ts[1] != py[1] or (ts[0] == 2 and ts[2].strip() != py[2].strip()):
        return first_difference(ts, py)
    return None


def first_difference(ts: Answer, py: Answer) -> str:
    a, b = ((answer[1] + answer[2]).strip().splitlines() for answer in (ts, py))
    only = lambda x, y: next((line.strip()[:300] for line in x if line not in y), "(nothing of its own)")
    return f"  only TypeScript: {only(a, b)}\n  only Python:     {only(b, a)}"


def questions(validates: bool) -> Iterator[tuple[str, list[str], list[str]]]:
    if validates:
        yield "validate", TS + ["validate", "cards", "forms"], PY_VALIDATE + ["cards", "forms"]
        yield "validate --no-schema", TS + ["validate", "--no-schema", "cards", "forms"], PY_VALIDATE + ["--no-schema", "cards", "forms"]
    yield "check", TS + ["check", "usedesign.config.yaml"], PY_CHECK + ["usedesign.config.yaml"]


Case = tuple[str, dict[str, Any], bool]


def probe(case: Case, base: str) -> list[tuple[str, str, str]]:
    label, spoiled, validates = case
    where = tempfile.mkdtemp(dir=base)
    try:
        write_repository(where, spoiled)
        found = []
        for name, ts, py in questions(validates):
            if wrong := compare(ask(ts, where), ask(py, where)):
                found.append((label, name, wrong))
        return found
    finally:
        shutil.rmtree(where, ignore_errors=True)


def paths_of(value: Any, prefix: tuple[Any, ...] = ()) -> Iterator[tuple[Any, ...]]:
    """Every key, and every entry of a list whose shape no earlier entry of it has."""
    if isinstance(value, dict):
        for key, inner in value.items():
            yield (*prefix, key)
            yield from paths_of(inner, (*prefix, key))
    elif isinstance(value, list):
        shapes = set()
        for i, inner in enumerate(value):
            shape = frozenset(inner) if isinstance(inner, dict) else type(inner).__name__
            if shape not in shapes:
                shapes.add(shape)
                yield (*prefix, i)
                yield from paths_of(inner, (*prefix, i))


def spoil(document: dict[str, Any], path: tuple[Any, ...], value: Any) -> dict[str, Any]:
    copied = copy.deepcopy(document)
    parent = copied
    for key in path[:-1]:
        parent = parent[key]
    if value is DELETED:
        del parent[path[-1]]
    else:
        parent[path[-1]] = copy.deepcopy(value)
    return copied


def cases_of(name: str) -> Iterator[Case]:
    file, document, validates = DOCUMENTS[name]
    for path in paths_of(document):
        for value in VALUES:
            said = "deleted" if value is DELETED else "= " + json.dumps(value)
            yield f"{name}: {'.'.join(map(str, path))} {said}", {file: spoil(document, path, value)}, validates


def main() -> int:
    parser = argparse.ArgumentParser(description="Spoil one field at a time and compare the two implementations.")
    parser.add_argument("documents", nargs="*", metavar="document", help=f"{', '.join(DOCUMENTS)}; unless named, all but {', '.join(NOT_YET)}")
    parser.add_argument("--only", default="", help="only the cases whose name holds this text")
    parser.add_argument("--sample", type=int, default=0, help="this many cases instead of all")
    parser.add_argument("--seed", type=int, default=1, help="which sample (1)")
    parser.add_argument("--workers", type=int, default=os.cpu_count() or 2, help="cases asked at once")
    args = parser.parse_args()
    for name in args.documents:
        if name not in DOCUMENTS:
            parser.error(f"no document '{name}'; there are {', '.join(DOCUMENTS)}")
    if not os.path.exists(TS[1]):
        parser.error("impl/typescript is not built: npm ci && npm run build in impl/typescript")

    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # a Windows console may be of another code page
    base = tempfile.mkdtemp(prefix="usedesign-fuzz-")
    try:
        # The repository must be accepted as it stands: an error of its own would stand in for the one asked about.
        sound = os.path.join(base, "sound")
        write_repository(sound, {})
        for name, ts, py in questions(True):
            for who, command in (("TypeScript", ts), ("Python", py)):
                code, out, err = ask(command, sound)
                if code != 0:
                    print(f"{who} `{name}` does not accept the repository the cases are made of (exit {code}):\n{out}{err}")
                    return 2

        named = args.documents or [name for name in DOCUMENTS if name not in NOT_YET]
        cases = [c for name in named for c in cases_of(name) if args.only in c[0]]
        if not cases:
            print("no cases: --only matched nothing")
            return 2
        if 0 < args.sample < len(cases):
            cases = random.Random(args.seed).sample(cases, args.sample)
        print(f"{len(cases)} cases of {', '.join(named)}", flush=True)
        if not args.documents:
            print(f"not asked: {', '.join(NOT_YET)} (tests/fuzz/README.md says why)", flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            found = [f for result in pool.map(lambda c: probe(c, base), cases) for f in result]
    finally:
        shutil.rmtree(base, ignore_errors=True)
    for label, name, wrong in found:
        print(f"\n{label} [{name}]\n{wrong}")
    print(f"\n{len(cases)} cases, {len(found)} answers differ" if found else "both implementations gave the same answer in every case")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
