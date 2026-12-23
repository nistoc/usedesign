# Conformance corpus

A shared set of cards with agreed verdicts. **Every implementation must reproduce them** —
including the diagnostic codes, not merely the pass/fail outcome.

## Why this exists before any implementation does

Two validators that disagree turn "a valid card" into "a card that happens to satisfy the
validator you installed". At that point the format has dialects, and a catalogue is only as
trustworthy as the tool that last checked it — which is the disease this project exists to treat.
Writing the corpus first also keeps it honest: a corpus written *after* an implementation tends
to enshrine that implementation's bugs as the standard.

Agreeing on the *code* matters as much as the verdict. Two tools that both reject a card but
disagree on why cannot be used interchangeably in a pipeline, and their messages teach users two
different mental models of the format.

**What the agreement covers, and what it deliberately does not.** It covers every *verdict*:
`validate` and the six checks. It does not cover `scaffold`, which lives in the TypeScript
implementation alone. Scaffolding decides nothing — it writes drafts that are guaranteed to fail
validation, and any disagreement between two generators is settled a moment later by the
validator both must obey. Requiring a second generator would buy no safety and would make the
"two implementations agree" job fail for a command whose output is checked by the agreement
itself. Written down because an unexplained asymmetry in CI eventually gets "fixed" by somebody
who no longer knows why it was there.

## Layout

```
manifest.yaml          the list of cases with expected verdicts and codes
cases/valid/*.op.md    cards that must be accepted
cases/invalid/*.op.md  cards that must be rejected, each with its codes
cases/*/forms/*.contract.md
                       form contracts, accepted or rejected the same way

checks/manifest.yaml   the same idea for the checks against a repository
checks/cases/<name>/   a config plus what the check consumes: a route
                       inventory for check 1, a JUnit XML report for check 2,
                       a storage inventory for check 4, form contracts and a
                       form inventory for check 5; check 6 reads the cards alone
```

Each case says which check it exercises (`check: 1` to `check: 6`) and is run through that one
only, so a missing inventory is not held against a coverage case. It carries `expect` (`pass` or
`fail`), `codes`, `warnings`, `absent_warnings` and, since round 37, `warning_messages` as a card
case does (below), and since round 33
may carry `summary`: counts the check must return, compared by value and type — `{ calls_stated:
5, calls_compared: 0 }` pins the line that makes an unpressed control visible, which no code can;
since round 34 `calls_named_stated` and `calls_named_compared` pin how many of those controls name
an operation, and how many of them were compared.

A card case in `manifest.yaml` carries:

| Key | |
|---|---|
| `expect` | `valid` or `invalid` — the verdict |
| `codes` | errors that must be reported |
| `warnings` | warnings that must be reported |
| `absent_warnings` | warnings that must **not** be reported (round 28) |
| `warning_messages` | text that one reported warning must contain (round 28) |
| `note` | what the case probes, and what an implementation that fails it gets wrong |

The lists name codes that must be present (or absent), never the complete set: a case is named by
what it probes rather than by its card's id, so most cases also draw `filename_mismatch`, and a
card without tests draws `step_unproven`. `absent_warnings` is how a guard case pins a silence —
before it, a case that must stay quiet could not be told from a case that forgot to list a warning.
`warning_messages` pins what a warning names where the code alone could be right for the wrong
reason: `outcomes_indistinguishable` cases give the outcomes it groups, as both implementations
print them — in the order of the map, the grouped ones last, so a wider or a different group does
not match.

Both runners validate against the JSON Schema before the rules — the Python prototype since 1.4.3;
before, a case whose only point is what the schema accepts or refuses (the `step-source-*` cases
of round 28) was exercised by the TypeScript runner alone. No case here is refused by the schema
alone, so an implementation of the rules alone can still pass the corpus; that the two schema
layers print the same lines is held by [`validate-cli/run.sh`](../fixtures/validate-cli/run.sh).

Every card case is a real card, and its Markdown body explains what it is probing — read the case
before arguing with it.

Twenty-five of the `checks/` cases point at the same five example cards, so what varies between them
is only what the code is said to serve — which is the axis check 1 is about. The other cases carry
cards of their own.

## Diagnostic codes

| Code | Meaning |
|---|---|
| `no_owner` | Neither `scenario` nor `serves_step` — nobody can say who calls this operation |
| `maturity_without_evidence` | The claimed level lacks the evidence it requires (`implemented` path, `tested` note, `deployed` environment) |
| `maturity_without_tests` | `tested` or `in_production` claimed with an empty `tests[]` |
| `relaxation_without_rationale` | A concurrency mode weaker than the strictest, with no `rationale` |
| `unknown_step_reference` | A test or an interface points at a step id that does not exist |
| `duplicate_step_id` | Two steps share an id, making every reference to it ambiguous |
| `malformed_step_id` | A step id does not match `s<N>-<name>` |
| `malformed_operation_id` | An operation id does not match `<area>.<object>.<action>` |
| `missing_required_field` | A field required by the schema is absent |
| `missing_transport` | An interface does not declare its transport |
| `write_without_effect` | `data_transition: null` with neither `mutates` nor `provenance: none` |

An implementation may report **additional** codes beyond these, and may cover only part of the
corpus — but whatever it does report must agree with the table above. Silently renaming a code is
how a fork begins.

### Check 1 — comparing cards against the code

| Code | | Meaning |
|---|:--:|---|
| `wild_endpoint` | error | A route is served and declared by no card |
| `phantom_route` | error | A card declares a route the code does not serve |
| `inventory_empty` | error | An inventory with no routes — almost always a failed dump |
| `inventory_malformed` | error | Missing `usedesign_inventory: 1`, missing `produced_by`, or an unknown method |
| `inventory_missing` | error | No inventory at all. Check 1 is then reported as **not run**, never as passed |
| `no_cards_found` | error | The card patterns matched nothing — a run with nothing to disagree with is not a passing run |
| `incomplete_rest_interface` | error | A card declares `http_rest` without a method or a path |
| `incomplete_ipc_interface` | error | A card declares `ipc` without a command (round 37) |
| `dead_exclusion` | warning | An exclusion that hid nothing |
| `ambiguous_shape` | warning | Two cards declare routes that normalise to the same shape; the checker cannot tell them apart |

### Check 2 — comparing cards against a test run

| Code | | Meaning |
|---|:--:|---|
| `test_not_found` | error | A card names a test no report entry matches — renamed, moved, or never written |
| `test_failing` | error | The named test ran and failed. For a parametrised family, one failing case is enough |
| `test_skipped` | error | The named test was skipped. Louder than absent on purpose: a skipped test keeps its name |
| `step_unproven` | error | Steps with neither a test nor a declared gap, one finding for a card. A warning when no report is available, an error when one is |
| `report_missing` | error | No report, or a path that cannot be read as a file. Check 2 is then **not run**, never passed |
| `report_empty` | error | A report with zero cases — a failed run, not a suite without tests |
| `report_malformed` | error | The report is not well-formed XML — a run that stopped while writing it leaves such a file — or it declares a DOCTYPE |

### Check 3 — comparing a maturity claim against its evidence

| Code | | Meaning |
|---|:--:|---|
| `evidence_path_missing` | error | `implemented` names a file that is not in the repository |
| `maturity_without_passing_test` | error | `tested` or above with no named test passing in the report |
| `evidence_undated` | warning | An unverifiable claim with no date — it can never go stale |
| `evidence_stale` | warning | A dated claim past the horizon. Reports silence, not absence |
| `maturity_understated` | warning | A card below `implemented` with a passing test on its last step. Advisory, and narrowed twice already |

### Checks 4, 5 and 6

Their codes, and what each means, are in [SPEC §7.4, §7.5 and §7.7](../../SPEC.md). The cases that
pin them are in `checks/manifest.yaml`, under `check: 4`, `check: 5` and `check: 6`.

## What the corpus deliberately does not test

**Meaning.** `tested: "soon"` satisfies the rule that a tested note exists, and the card corpus
accepts that, because a schema validates form. Confirming that the listed tests exist and pass is
the checker's job against a real repository — see
[SPEC §7](../../SPEC.md#7-the-checks). The corpus draws that boundary on purpose rather than
pretending it is not there.

The `checks/` cases are the first crossing of that boundary: they compare cards against a stated
route inventory. They still do not run anything — the inventory is a fixture, not a live
application — but the disagreement they detect is with the code, not within the card.

## Running it

```
node impl/typescript/dist/cli.js conformance   # build first; --cards or --checks for one half
python impl/python/validate.py --conformance
python impl/python/check.py    --conformance
```

Both implementations run the corpus and compare their verdicts and codes against the manifests.
Any future implementation is expected to offer an equivalent entry point.

## Adding a case

1. Write a real card that isolates **one** rule, and say in its body what it probes.
2. Add it to `manifest.yaml` with the expected verdict and, for invalid cards, the codes.
3. Confirm every existing implementation still agrees. A case that only one implementation passes
   is a bug report against the others, not a merge.

If a case turns out to be wrong, fix the case — never special-case it inside one implementation.
