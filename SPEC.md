# Operation Card — Specification v1.15

> **Status:** v1.15 — v1.0 declared 2026-09-13, rounds 26–39 added to it without breaking it, and
> v1.6 wrote down how its text is read (§6); §8 says what the number promises. This document
> defines the Operation Card format: a single description of one operation that several
> consumers — UI, data model, external contracts, service-to-service contracts, tests and
> database migrations — all read from and point back to.
>
> The format is deliberately boring: YAML front matter for machines, Markdown body for humans.
> No new language, no compiler, no runtime.

---

## 1. The problem this format exists for

In most systems the answer to *"what can this platform do?"* is scattered across four genres
that never agree with each other:

| Genre | Answers | Cannot answer |
|---|---|---|
| API specification (OpenAPI, …) | Which endpoints exist | Which screens use them, what is tested, why it exists |
| Architecture decision records | Why a decision was made | What implements the decision |
| Test suite | What currently passes | Which behaviour is *not* covered |
| Tribal knowledge & code comments | Everything else | Anything, to anyone who has not read that file |

None of them is a catalogue of operations, and none of them lets an artifact — a test, a screen,
a contract, a migration — declare **what it implements** and **which stage of life it belongs to**.

An Operation Card is that missing unit.

### 1.1 Where collaborative modelling fits

Event Storming and Domain Storytelling are the nearest neighbours, and they are **not
competitors**. They are the half that comes before: a room agreeing on what happens, using the
same unit this format uses — the thing that happens, not the layer it lives in. Steps here are
close relatives of commands and policies there; `data_transition` is the aggregate's move.

Three differences decide the division of labour:

| | Collaborative modelling | Operation Cards |
|---|---|---|
| **When** | before the code exists | against code that runs |
| **What counts as true** | the agreement of the room | what the system states about itself — its own route list, its own test report, the keys of its own live store |
| **What survives the session** | a wall of stickies, then a photograph in a wiki that ages silently | a file the next build compares with reality |

They chain without strain: the workshop yields the vocabulary and the boundaries, the cards turn
that result into files that cannot lie for long. A sticky reading "request rejected" becomes an
outcome named `rejected` — and from then on, if the code stops producing it or the screen stops
showing it, somebody learns the same day rather than the following year.

What this format adds on top is not a better picture but a worse one to fake: maturity that must
name its evidence (§7.3), outcomes that must say what the user sees (§5.7), storage that must
match the live store (§7.4), and gaps that must be written as lines rather than left as silence.

---

## 2. Core principles

1. **One file, one operation.** The file name equals the operation `id`. No collections.
2. **Axes never merge.** Maturity, execution steps, data lifecycle, version, async job state and
   suspension are six different things. Systems that squash them into a single `stage` field fall
   apart.
3. **Every weakening is explained.** Any relaxation — no optimistic locking, no audit trail,
   no owning scenario — must carry a `rationale`. A silent relaxation is a spec bug.
4. **Claims cite source.** Anything asserted about the implementation carries `source:` — a
   path, optionally with `:line` or `#Symbol` (§5.7). An unsourced claim is treated as unverified.
5. **Gaps are written down as lines.** `coverage_gaps` is a tool, not an admission: a missing
   line is invisible, a present line is reviewable.

---

## 3. Three levels

```
Scenario   — a user goal, told in human terms          ("A member borrows a book")
  └─ Operation — one atomic action with a stable id     (library.loan.checkout)
       └─ Step  — one stage inside that action          (s3-member-standing)
```

Only the operation is a file. A scenario is a name shared by several cards; a step is a section
inside one. That is deliberate: the catalogue has exactly one kind of file in it.

Humans read scenarios. Tests, screens and contracts attach to operations and steps.
An operation that belongs to no scenario must declare whom it serves (`serves_step`) —
otherwise nobody knows who calls it, and it is probably a forgotten endpoint.

---

## 4. The axes of life

This is the heart of the format. Each axis changes at its own pace and is owned by different
artifacts.

| Axis | Field | What it describes | Changes |
|---|---|---|---|
| **A · Maturity** | `maturity` | How far the operation is built: conceived → … → in production | Weekly, as work lands |
| **B · Steps** | `steps[]` | What happens during execution, including failure branches | Only when behaviour changes |
| **C · Data lifecycle** | `data_transition` | What the operation does to the state of the record | Almost never — it is the domain model |
| **D · Version** | `since` | Since which migration / release the operation behaves this way | Every release |
| **E · Async job** | `async_execution.job_states` | The life of background work started by the operation | Only for async operations |
| **F · Continuation** | `continuation` | The operation stopped and cannot proceed until a person decides | Only for operations that can suspend |

**Why they must stay apart.** A test attaches to a *step* (axis B) and by existing moves
*maturity* (axis A). A screen covers a *set of steps*. A migration attaches to *neither* — it
belongs to axis D, which is exactly why migrations end up orphaned in every traceability scheme
that has only one stage field.

**Axis B is not axis C.** Steps are states of *executing the operation*; the data transition is
the state of *the record itself*. A publish operation has its own steps **and** moves a record
from draft to published. Conflating the two is the second classic mistake.

**Axis E is neither.** A job may reach `succeeded` while the record it produced stays `draft`.

**Axis F is not axis E**, though both mean *"the response does not tell you it is over"*. An async
job progresses on its own and you watch it; a suspended operation progresses **not at all** until
somebody decides. If everyone walks away, the first still finishes and the second never does.
Axis F arrived in round 7 — the format was published with five axes, and the sixth is the reason
this section is no longer called "the five axes".

---

## 5. Fields

Legend: ⬛ required · ⬜ optional · 🔶 conditionally required

### 5.1 Identity

| Field | | Meaning |
|---|:--:|---|
| `id` | ⬛ | Stable identifier, `<area>.<object>.<action>` — three segments, more allowed when a domain needs them. **Never changes**: tests and code point at it |
| `title` | ⬛ | Human-readable name |
| `scenario` | 🔶 | The user goal this operation is part of. Required unless `serves_step` is present |
| `serves_step` | 🔶 | `{ operation, step, purpose }` — this operation is a helper serving a step of another one |
| `actors` | ⬛ | Who invokes it: roles, service identities, agents |

### 5.2 Axes

| Field | | Meaning |
|---|:--:|---|
| `maturity` | ⬛ | `conceived` · `designed` · `implemented` · `tested` · `in_production` · `deprecated` |
| `maturity_evidence` | 🔶 | Required from `implemented` upward — **a level may not be claimed without its evidence**. A `conceived` or `designed` operation has nothing to prove yet. The three keys are not the same kind of claim; see below |
| `data_transition` | ⬜ | `{ from, to }` — axis C. `null` for read-only operations and for writes that do not change state. `to` may be **a set of states** with `determined_by`, for operations whose destination comes from the record's own history; `from` may be **a set** too — the operation departs from any of them (resume from `finished | partial | abandoned`), which is what `from: any` used to hide |
| `mutates` | 🔶 | Fields changed, when `data_transition` is null but the operation still writes |
| `since` | ⬜ | `{ migration, note }` — axis D. The one place where migrations stop being orphans |

```yaml
maturity_evidence:
  implemented: src/loans/CheckoutHandler.ts        # or a list, for an operation spanning files
  tested: 7 tests                                  # advisory prose; a leading number is compared with tests[]
  deployed: { env: production, since: 2026-07-12 }  # or a bare env name, which never expires
```

**The three keys differ in what a checker can do with them, and the format should not pretend
otherwise:**

- `implemented` names code and **can be verified** — the file must exist. A trailing `:line` is
  discarded (§5.7). One operation may span an endpoint and a worker, so a list is permitted.
- `tested` is **advisory prose**. The enforced rule is not this text but the report: a card
  claiming `tested` or above must name a test that exists and passes. Counting in prose what
  `tests[]` already lists exactly is a second, unchecked copy of a known fact.
- `deployed` **cannot be verified by any checker** worth building. Give it a `since` date and it
  can go stale — a bare environment name never can, and a claim that never asks to be re-examined
  is how a catalogue becomes a museum. Staleness is a warning, never a build failure.

**Undo operations, and why `to` may be a set.** An operation that reverses a lifecycle change
returns the record to *the state it held before* — which differs from record to record. A single
constant is false for half of them, and naming a variable (`to: previous_state`) puts a word
where a value belongs and can be checked by nothing. So:

```yaml
data_transition:
  from: retired
  to: [draft, published]
  determined_by: the state the record held before it was retired
```

`determined_by` is required whenever `to` is a set: a list of destinations with no rule for
choosing between them is worse than one wrong constant, because it looks complete. The rule may
be anything the destination actually depends on — the record's history for an undo, its
completeness for a finish, a request field for a bulk dispatch. Round 8 wrote this field for undo
operations and said so; round 9 found the other cases, and the field fitted them unchanged. What the
consumer gains is the thing it actually needs — **the set of states this operation can leave a
record in**, which a single false constant never gave it.

### 5.2c Operations over many items

An operation may process a list, and a failure on one item may not stop the others. `steps[]`
cannot say this: its shape is **violated → stopped → error code**, and a per-item failure inside
a success fits none of the three.

```yaml
per_item:
  applies_to: ids
  independent: true
  reported_in: results
  failures:
    - { code: not_found,          means: the item does not exist }
    - { code: invalid_transition, means: the item cannot make that move }
```

**Note the absence of `http`.** A per-item failure has no status of its own — it is data inside
somebody else's success. Giving it one would rebuild the same falsehood one level down.

With `per_item` present, per-item conditions leave `steps[]`, which then holds only what stops
the whole call: authentication, a malformed body, an empty list.

**Checked:** an `on_violation` answering 2xx is a warning normally
(`violation_with_success_status`) and an **error** when `per_item` is declared
(`per_item_failure_as_violation`) — the rule tightens exactly when the vocabulary to say it
truthfully exists.

### 5.2d Several operations on one route

`POST /things:batch` with `op` in the body may publish, archive, duplicate or delete. Those are
different operations — different reversibility, different transitions, different permissions —
and a card is one operation.

```yaml
interfaces:
  rest:
    path: /v1/things:batch
    dispatch: { by: op, value: publish }
```

One card each, all truthful. `ambiguous_shape` no longer fires on cards sharing a route when
their `dispatch.value` differ; it still fires when two cards claim the same route the same way,
or with no dispatch at all — which is the case it was always meant to catch.

The route shape itself is unchanged by `dispatch`: the inventory knows nothing about request
bodies, and the comparison in check 1 must stay a comparison of routes.

### 5.2e Variants of one operation

A service often exposes one operation twice: to the person who owns the data, and to an
administrator or an agent acting on their behalf. The twin runs the same code behind a different
door — its own route, its own permission, often a consent check and an audit line — and everything
past the door is the original's. Written as an independent card, the twin copies every step and
demands every proof twice; written as nothing, it leaves a served route undeclared.

```yaml
id: library.loan.checkout.on-behalf
variant_of:
  card: library.loan.checkout            # the original — a card in the same set
  shared: src/loans/CheckoutHandler.ts   # code both run; listed in BOTH cards' `implemented`
  inherits: [s3-available, s4-limit, s5-commit]
```

The variant still lists **all** of its steps — its own door first, then the inherited ones under
the original's ids — so the card reads complete on its own. What changes is where proof may come
from. **An inherited step is proven by the original's tests only when all of these hold:**

1. the original exists, and the step id is one of its steps;
2. `shared` is a path in the `implemented` evidence of both cards — the claim that the same code
   carries the step is made in writing, where a checker can compare it;
3. the original proves the step with its **own** tests — a step the original itself inherited, or
   declared as a gap, passes nothing on;
4. **the variant is wired**: at least one of its own tests, passing, covers its **last** step. A
   file name cannot see the arguments the variant passes into it — a twin that forwards `null` where
   the original passes an id would inherit proofs it never earned. One test that goes all the way
   through on the variant's own route is the proof that the door opens onto that room.

The door's own steps — permission, consent, audit — are proven by the variant's own tests, as for
any card. A step with its own passing test is proven directly and never needs the inheritance.

**Checked.** Validation: `variant_inherits_unlisted_step` (an inherited id missing from the card's
own `steps[]`) and `variant_shared_not_implemented` (`shared` absent from the card's own
`implemented`), both errors. Check 2: `variant_of_unknown`, `variant_step_unknown` and
`variant_code_not_shared` are errors, and the steps they touch get no credit; `variant_unwired` is an
error with a report and a warning without one, and **none** of the inherited steps is credited —
reported once, not once per step. Credit never chains. The summary counts inherited steps
separately, so a catalogue proven mostly by inheritance says so.

### 5.2a Outcomes

Not every ending is a success-as-usual or a violated step. An operation that searches, resolves a
name or answers a question can **reach the end and honestly return nothing** — no rule broken,
nothing to fix, the work done.

```yaml
outcomes:
  - id: answered
    means: The catalogue covered the question
    http: 200
    carries: [context, answer]
  - id: not_covered
    means: Nothing in the catalogue covers it — an honest empty answer, not a failure
    http: 200
    carries: []
```

**The test that separates an outcome from a violated step:**

> *Can the caller fix this by changing the request?*
> Yes → it is a violated step. No → it is an outcome.

A missing field: fix the request. A stale revision: refetch. Nothing in the catalogue: **no
request makes an absent record present.** Writing that as `on_violation` with a success status
lies twice — it was not a violation, and the field naming error codes now holds a success.

`outcomes` is optional, and belongs only where an operation has more than one terminal ending
*and they differ in shape*. One ending, or several sharing a shape, stays prose in a step's text.

The machinery is not new: `async_execution` has always carried `job_states` and `terminal`. The
format could always say *"there are several end states, these are final"* — it was locked inside
axis E, available only when the response did not mean the work was done. This unlocks it for
operations that answer immediately.

**Checked:** every `outcomes[].http` must appear in that interface's `responses[]`
(`undeclared_response`).

### 5.2b Continuation (axis F)

An operation can stop and be unable to continue until **somebody decides**. The next call carries
the decision and resumes where the first stopped.

```yaml
continuation:
  after: ambiguous              # the outcome that suspends the operation
  resumed_by: human             # human | caller
  carries: selected_candidate   # what the resuming call must bring
  same_operation: true
```

At a glance this looks like axis E — both are *"the response does not mean it is over"*. The
difference decides whether anyone should wait:

| | Async execution (axis E) | Continuation (axis F) |
|---|---|---|
| Who moves it forward | the system, on its own | **a person** |
| What the caller does | watches (`observe_via`) | **decides** |
| If everybody walks away | it still finishes | **it never finishes** |
| What the second call is | a status query | this operation, resumed |

`observe_via` is precisely the field that cannot be filled in here: there is nothing to observe.
The work is not slow, it is *stopped*.

It is a separate axis for the same reason the other five are separate — an operation can be
asynchronous and resumable, one, the other, or neither. Folding this into `async_execution` would
make one imply the other, which is the mistake the axes exist to prevent.

**Checked:** `continuation.after` must name a declared outcome **or a job state**
(`continuation_without_outcome`). Round 8 required an outcome, because its single example
suspended on one; a request thread suspends on `done`, a *job state*, and waits there for a
person. The axis survived that contact — its check did not, which is what a rule written from one
example does.

### 5.3 Steps (axis B)

```yaml
steps:
  - id: s<N>-<short-name>          # ⬛ stable — tests attach to it
    text: <what happens>           # ⬛ plain language
    on_violation:                  # ⬜ present on steps that can refuse the call
      error: <error code>
      http: <status>               # for HTTP transports
      jsonrpc_code: <code>         # for JSON-RPC transports
      payload: [<field>, …]        # ⬜ what the refusal returns, so the caller can act on it
    emits_notice: <code>           # ⬜ a side effect reported on success, not a violation
    rationale: <why it works this way>   # ⬜ required when non-obvious
    source: <path>[:line | #Symbol]   # 🔶 when asserting a fact about code (§5.7)
    short_circuit:                 # ⬜ the call can end at this step (below)
      when: <when the short path is taken>
      returns: <what the call answers on it>
      runs_again: [<later step id>, …]   # ⬜ the later steps that still run; no other later step does
      binds: [<request part>, …]   # ⬜ what the short path is keyed on
      unbound: [<request part>, …] # ⬜ what it is not keyed on: body, header:<name>, query
      on_unbound: <…>              # 🔶 when `unbound` is not empty
```

`on_violation` describes a refusal; `emits_notice` describes something the operation *did* and
reports. Keeping them apart matters: a side effect announced in an error channel reads to the
caller as a failed call.

Step ids are **never renumbered or reused**. A step inserted in the middle takes the next free
number and sits wherever it belongs in the list — so `s7` running before `s6` is normal and
correct. **Ids are identifiers, not positions**; the order of the list is the order of execution.

This rule looks fussy until it is broken. Renumbering to keep the list tidy silently moves every
external reference — a test that covered `s6-audit` now claims to cover whatever took that
number. The tidiness is visible; the damage is not.

**A step where the call can end early (round 32).** The list is the order of the usual path. Some
steps end the call before the list does: a replay by idempotency key sends a stored answer back; an
operation already done answers with what stands. `short_circuit` on such a step says when the short
path is taken (`when`), what the call answers on it (`returns`), and which later steps still run on
it (`runs_again`). **Every other later step does not run on the short path.** That default is the
usual shape of the code — the handler is not called — so a step added to the list later is skipped
on the short path until someone names it, and the skipped steps are never written down: they are
the later steps `runs_again` does not name. The steps before the field run on both paths. A later
step that runs on the short path in one outcome only — an audit line written when a check that runs
again refuses — is not named in `runs_again`; `returns` says it in words.

Validation holds the field to the card's own list:

| Code | When |
|---|---|
| `short_circuit_unknown_step` | `runs_again` names an id that is not one of this card's steps |
| `short_circuit_step_not_after` | `runs_again` names a step that does not stand after the step with the field — it has already run on every path, and naming it contradicts the order of the list |
| `short_circuit_malformed` | `short_circuit` is not a map, has no `when` or no `returns`, or writes `runs_again`, `binds` or `unbound` as one value instead of a list |
| `guard_bypassable` (warning) | `unbound` is not empty and `on_unbound` does not say what a call that differs there receives |

`binds` and `unbound` name the parts of the request the short path is and is not keyed on — the
sender, the method and the path; the body, `header:<name>`, `query`. A part in `unbound` may differ
from the call whose answer is sent back, and a guard that reads it is then passed with another
call's answer: a body the guard would refuse receives the first call's success. `on_unbound` says
what such a call receives, in words, as `on_duplicate` does for a duplicate (§5.4); the warning
keeps the gap in view until it does. ⚠️ **Whether `unbound` is complete, the checker cannot see**:
it does not read code, and a header the author forgot draws no warning. The field makes the claim
checkable in its form and visible in every run, not true.

**Why the field exists.** Round 32 measured a pilot's 24 writes "on behalf of" a user. A replay by
`Idempotency-Key` checks the target user and their consent again, then sends the stored answer;
the precondition, every domain step and the commit do not run, and neither does the audit line
when the stored answer goes out — a refusal on the re-check is audited. The cards said so
in prose, and the list of steps could not: one card listed its If-Match check before the replay
for seven weeks, every step with a passing test, until the code was read again. The same reading
found that the key binds neither the body nor the headers — the same key with another body receives
the first 2xx, and the new body is never checked. Neither form of the field would have caught the
misplaced If-Match by itself; a field the checker can hold to the list is still more than prose
nothing reads.

### 5.4 Concurrency

```yaml
concurrency:
  mode: <one of the seven below>   # ⬛
  rationale: <why>                 # 🔶 required for every mode except the strictest
  formula: <…>                     # 🔶 for idempotency_by_formula
  on_duplicate: <…>                # 🔶 for both idempotency modes; allowed for etag_required
  source: <path>[:line | #Symbol]  # ⬛ (§5.7)
```

| Mode | Meaning |
|---|---|
| `etag_required` | Caller must send the current revision; mismatch is rejected |
| `etag_optional` | The revision is honoured **when sent** — mismatch is rejected — but a request without one is accepted. The honest state of a surface being migrated to `etag_required` one flag at a time; measured on a live service where every write was exactly this and the vocabulary offered only a lie in each direction |
| `server_read_version` | The caller sends no revision; the server keeps its own. The handler reads the record, decides, and writes only over the revision it read — a conditional write — so a writer who got in between is refused, not overwritten. The protection is real, but it guards the server's own read-then-write window, not the caller's view: a caller who looked at an older state is not refused. The `rationale` names the revision read, the condition on the write, and what the refused writer receives |
| `idempotency_by_header` | Caller supplies an idempotency key |
| `idempotency_by_formula` | The server derives the key from the payload |
| `none_by_design` | No protection needed — the operation is idempotent by construction |
| `none_unexplained` | No precondition is read, and the code gives no reason. A measured absence, not a design: the card says what it saw, and the `rationale` records the measurement — which neighbours require one, what was searched. Always a warning (`concurrency_unexplained`), so the gate keeps the debt visible until someone explains it (then `none_by_design`) or adds one (then an `etag_*` mode) |

**Why the sixth mode exists.** Round 22 was the first card a pilot's backend role wrote unaided:
a soft delete that reads no `If-Match`, between two neighbouring deletes that require it, with
no comment and no flag to say why. The five modes offered `none_by_design` — an assertion of
intent where only an absence had been measured — and the author wrote it, then wrote the
contradiction into `rationale`, the one field nothing checks. The mode was added so that a
measured absence has a name of its own, and so that the gate, not prose, carries it forward.

**Why the seventh mode exists.** Round 29 is the same failure in the other direction. A pilot's
backend role described the five writes of a request queue: each reads the request, checks the
transition, and writes on condition that the stored timestamp is still the one it read; a writer
who got in between gets 409, and the caller sends nothing. The six modes offered `none_by_design`
— "no protection needed" — and the author wrote it, then explained in `rationale` that a
conditional write does protect it. The label said the opposite of the code. `etag_optional` would
have been wrong too: there is no revision the caller could send. The seventh mode names what the
code does. Like every mode but `etag_required`, it needs a `rationale`
(`relaxation_without_rationale`).

`on_duplicate` is required for the two idempotency modes, and **permitted for `etag_required`**:
a stale revision is a collision outcome the caller must handle, and stating it is more useful
than leaving it to be inferred from the status code.

> This field exists because real systems mix these modes, and the reasoning usually survives only
> in a code comment next to one of them.

### 5.5 Quota

Required when call frequency is limited.

```yaml
quota:
  scheme: <how it is counted>            # e.g. per_credential_per_minute
  categories: { <name>: { bucket: <n>, window_min: <m> } }
  applies_to: <whom>                     # ⚠️ see below — the field that surprises integrators
  on_exceeded: { error, http?, jsonrpc_code?, retry_after }
  storage: <where counters live>
```

**`applies_to` is free text on purpose** — real limiters are scoped by whatever the system
authenticates with, and no fixed vocabulary survives contact with that. But it must be spelled
**identically across every card in one catalogue**: `api_key_callers_only` in one card and
`api_token_callers_only` in another describe the same rule in two words, and nothing will catch
it. Pick the wording once, alongside your credential names, and treat it as a term.

> Quota is **neither** a role **nor** concurrency. A role answers *who may*; concurrency answers
> *what happens on collision*; quota answers *how often*. For an external consumer, the difference
> between "10 writes per minute" and "unlimited" is part of the promised contract — and it is
> frequently invisible because it depends on **how the caller authenticated**.

### 5.6 Async execution (axis E)

Required when the response does not mean the work is done.

```yaml
async_execution:
  job_states: [queued, running, succeeded, failed, cancel_requested, cancelled]   # ⬛
  terminal:   [succeeded, failed, cancelled]                                      # ⬛
  worker:      <path to the worker>                                               # ⬛
  observe_via: <status endpoint>                                                  # ⬛
  cancel_via:  <cancel endpoint + required role>                                  # ⬜
  s2s_dependency:                                                                 # 🔶
    service: <whose service>
    purpose: <what for>
    failure_mode: <what happens when it fails>
```

### 5.7 Interfaces

```yaml
interfaces:
  rest: { transport: http_rest, method, path, headers_required[], responses[],
          contract_version: <media type>, source }
  rpc:  { transport: json_rpc, tool, scope_required, source }
  ipc:  { transport: ipc, command, source }
  ui:   { transport: ui, screen, control, covers_steps[], covers_outcomes{}, before, source }
  ui-<caller>: { the same shape — one entry per calling screen when several call the operation }
```

At least one interface is required. Each interface declares its `transport`
(`http_rest` · `json_rpc` · `in_process` · `ipc` · `ui`) — without it, `on_violation.http` is
meaningless for protocols whose errors are numeric RPC codes.

`ui.covers_steps` is the mechanism that makes UI/API drift visible: if a screen claims to cover a
step that does not exist, the checker fails.

`ipc` is a command one process of an application calls in another (round 37): a window of a
desktop application asks the process beside it, and there is no HTTP. `command` is the name it is
registered under, and check 1 compares it with what the application registers (§7). `in_process`
stays the word for a call that has no such name.

**One operation, several screens.** The map is open: `rest`, `rpc` and `ui` are the usual names,
not the only ones. When several screens call one operation, each gets its own entry — `ui`,
`ui-copy`, `ui-background` — with its own `control`, `covers_steps[]` and `covers_outcomes{}`,
and every rule below runs per entry, so `outcomes_indistinguishable` names the screen it is true
of. Round 23 measured a create called from three places — a form, a "copy to mine" button, and a
background job with no human behind it — and had written all three into one `control` as prose,
twice in a row, because this section showed three fixed keys. The keys were never fixed; the
document said less than the schema did.

**`covers_outcomes{}` — what the user of this interface sees for each declared outcome.** Round 10
traced one real button through its screen, its store, and back: of the four outcomes the server
declared, the screen showed two and swallowed both errors in a bodyless `catch` — a rollback
indistinguishable from success in the user's eyes. The card had no way to say it. This map is
that way:

```yaml
ui:
  transport: ui
  screen: SessionNavPanel
  control: button[data-action="finish-progress"]
  covers_outcomes:
    finished: footer label «Завершено»
    partial: footer label «Частично»
    unauthorized:          # null — declared NOT shown; a warning, never an error
    invalid_time_range:
```

Keys must name declared outcomes — an entry of `outcomes[]`, a `data_transition.to` value, a
step's `on_violation.error`, or a `per_item.failures[].code`; anything else is
`covers_unknown_outcome`, the residue of a rename. Once the map exists, **every** declared
outcome must appear in it: a missing one is `outcome_not_covered` (an error), while one
explicitly mapped to null is `outcome_unshown` (a warning). The asymmetry is the point — the
field forbids **silent** gaps, not honest ones. Since round 36 a silence someone chose can say
why, and is then no warning (below); null stays the silence nobody has decided.

**The default success has a name: `ok`.** Round 23 wrote two read cards whose screens could
describe every refusal and not the one ending the user came for. A read has no
`data_transition.to`, and with a single ending it has no `outcomes[]` either — the list exists
only for endings that differ in shape (§5.2a) — so the vocabulary held the failures and nothing
else, and "the panel shows the plan" had to go into `note`, where nothing checks it. `ok` is in
the vocabulary exactly when the operation names no success of its own; then a map without it is
`default_success_uncovered` (a warning, not an error: cards written before this round had no way
to name the success, and a gate must not turn red on them for a word that did not exist), and
`ok:` mapped to null is `outcome_unshown` like any other outcome. On an operation that *does* name
its successes, `ok` is the residue of a template and is `ok_reserved`, an error — the map must
say which of the named endings the user sees.

**The vocabulary is what this invocation can end with.** Job states are *not* in it, and the
line is not taste: a per-item failure arrives in this call's response while the user is looking
at the screen, whereas a job state is the record's later life, watched through `observe_via` by
another operation with a screen of its own. Round 10 wrote the rule with job states included —
they had been in hand for the continuation rule, which asks a different question — and the second
card the rule ever met failed six times, every error false: a *create* screen was required to
display `checking`, `executing`, `done`, `rejected`, `failed`, `archived`. Per-item failures went
the other way: they carry no status, so nothing named them, and a bulk screen that silently drops
them had no way to admit it.

**Values are what the user reads — and the words the user reads go inside «…» or “…”.** A value
may say more than the screen does: where the line appears, its colour, what stays open, which code
renders it. The line itself, as the user reads it, is quoted — as in the example above, whose
one-word labels are compared whole (rule 4 below) — and the checker compares the quoted words. When
two outcomes of one interface show the same words, `outcomes_indistinguishable` warns: between
*shown* and *not shown* sits a third state nobody notices — two endings wearing one sentence.
Measured on a real screen where `401` and `403` both surfaced as "something went wrong, try
again", so the one user who must give consent is told to do the only thing that cannot help.

```yaml
covers_outcomes:
  unauthorized: red status line «Could not save — try again»; the editor stays open
  not_found: the same «Could not save — try again», under the title   # one warning: same words
```

What is compared is specified, so that two checkers read a value the same way; where the two
reference implementations still differ, as they did in 1.2, is the last of the known limits below.

1. The value, trimmed of white space at both ends, case-folded — full Unicode case folding, as
   Python's `str.casefold()`: `ß` matches `SS` — and then NFC-normalised. Folding runs before NFC,
   in that order, so canonically equivalent values match in the common cases — an accent typed as a
   separate mark after its letter reads as the composed letter: `é` written as `e` and U+0301
   matches `é` written as one code point — but a few sequences do not (a known limit below).
   Canonical composition only, not NFKC: a full-width `Ｓ` stays apart from `S`.
2. Every outermost span in «…» or “…” is taken. Quotes pair as brackets do, each kind on its own: a
   quote of the same kind nests and belongs to the outer span — `«Copy to «Mine»: failed»` is one
   span — and a quote of the other kind inside a span is part of it. A closer with no opener is
   ignored; an opener never closed opens nothing, and the quotes after it are still read: in
   `«a «b c d» e` the one span is `b c d`.
3. In each span, every code point that is not a letter, a mark or a number (Unicode category L, M
   or N) is read as a space; runs of spaces collapse and the ends are trimmed. A mark belongs to the
   word before it: Devanagari writes most vowels as marks, and «सहेजा नहीं जा सका» and
   «सहेजी नहीं जा सकी», which differ only in them, stay two lines. So a mark is a word character
   only when it follows one — a letter, a number, or a mark already attached; a mark after a space,
   a symbol or the opening quote is read as a space. The U+FE0F that asks for an emoji's colour
   form is a mark too: after an emoji that is a symbol it is read as a space — «⚠️ Could not save»
   and «⚠ Could not save» are one line — and after a letter or a digit (ℹ️, the keycap 1️⃣)
   it stays in the word.
4. A span is kept only if it has at least two words of at least two letters each — marks and
   numbers do not count toward the floor. A glyph or a single word, such as «!» or «OK», is not a
   message.
5. The kept spans, as a set — order and repetition do not matter — are what is compared. A value
   with no kept span is compared whole, trimmed, case-folded and NFC-normalised (1.2 lowercased;
   folding and normalising only add matches). A set of spans never equals a whole value, and a
   null — *not shown* — is never compared.

Outcomes that compare equal form one group, and each group of two or more is one warning. The
comparison starts from what 1.2 compared — the value trimmed and lowercased — so every pair 1.2
reported is still reported; a 1.2 warning may grow, or merge with another. Folding and normalising
only add matches to 1.2's, never remove one: case folding a lowercased value gives what folding
the value itself gives (checked on every code point), NFC gives one result for one input, and
rules 2–5 read nothing but that result — so two values whose 1.2 keys are equal have equal keys
here.

Round 28 measured why the whole value was not enough: authors who re-measured a screen wrote the
context into every refusal, each value became unique, and refusals sharing one status line stopped
being reported, in silence. The rule has known limits:

- **A span without two words of two letters** — one word, a word and a number («Error 404»), a
  script written without spaces and without punctuation between phrases («保存できませんでした») —
  falls back to whole-value comparison. Punctuation does separate words: «保存失败，请重试» is two
  words, and is compared.
- **Anything else quoted counts as a message too.** A value that also quotes a button of two words
  or more, a heading or a record's name has a different set from a value that quotes the line
  alone, so outcomes sharing a line can go unreported; and the same two-word name quoted as context
  in two values joins them although their lines differ. Quote only the line the user reads; name a
  button or a record without quotes — or write the outcome as a pair (below), whose `shows` holds
  the line and nothing else.
- **An outcome this screen cannot reach** is compared too when its value quotes what it would show,
  unless it is written as a pair that declares it unreachable (round 35, below).
- **The checker never guesses sameness from prose.** "The same line as above" is not a reference —
  in the round's catalogue, phrases meaning "the same" pointed at the same screen line in 30 of 75
  values. Quote the line instead, or write the pair.
- **Canonical equivalence holds in the common cases, not in all.** Folding runs before NFC
  (rule 1), and folding turns U+0345 COMBINING GREEK YPOGEGRAMMENI into the letter `ι`, which NFC
  then cannot move past another accent: `α`, U+0345, U+0301 reads `αί`, while the composed `ᾴ`, or
  `α`, U+0301, U+0345, reads `άι` — two spellings of one character that compare apart. It takes
  polytonic Greek with the iota subscript typed before another accent; the order of rule 1 stays,
  and the conformance case `outcomes-quoted-fold-order` pins it.
- **The two runtimes read the same text since v1.6, and differ only in their Unicode tables.**
  Until 1.5 trimming was each runtime's own — Python's `strip()` also removed U+0085 and
  U+001C–U+001F, JavaScript's `trim()` also removes U+FEFF — and the Python prototype read YAML
  with PyYAML's scanner, which took a raw U+0085, U+2028 or U+2029 for a line break, refused it in
  an unquoted value, folded it inside quotes and kept a surrogate pair as two halves. Both trim as
  JavaScript does now and read YAML with one parser (§6), so a value compared whole is grouped
  the same way whatever it begins or ends with, and a raw U+0085 or U+2028 is the same character
  in both. Case folding, NFC
  and the letter/mark/number test follow the runtime's Unicode tables: measured with Python 3.14
  (Unicode 16) and Node 26 (Unicode 17), the two implementations group values the same way on
  every character both tables assign; an older runtime may read a newer character as neither
  letter, mark nor number, miss a newer case pair, or normalise a newer character differently.

**The line and its place, written apart (round 30).** A value can say which line it is instead of
leaving the checker to find it among the quotes: a pair of the line the user reads and the place
it appears, with the rest in a note.

```yaml
covers_outcomes:
  unauthorized:
    shows: Could not save — try again
    where: "[data-field=save-status]"
    note: the editor stays open, the draft is kept; pressing «Save Draft» again repeats the request
  not_found:
    shows: could not save. Try again!
    where: under the title          # one warning: the same line, wherever it stands
  conflict:                         # two lines on the screen: a list of pairs
    - { shows: Someone changed this plan, where: "[data-field=save-status]" }
    - { shows: Could not reload the plan, where: "[data-section=plan-error]" }
```

- **`shows`** is the line exactly as the screen renders it — no quotes needed, nothing else in it.
- **`where`** is the place: best the selector of the element that holds the line, words around it
  if the reader needs them.
- **`note`**, optional, is everything else — what stays open, what was reread, which code renders
  it. Moving a text value into `note` loses nothing.
- An outcome that puts **two lines or more** on the screen is a list of two or more pairs; one line
  is the pair itself, as `calls` writes one operation as its id (§7.5).

Text and null mean what they always meant, and one map may hold both spellings. A value that is
none of these — a pair without `shows` or `where`, either of them empty or not text, a key besides
the three, a list of one pair or of something else, a number — is `malformed_outcome_pair`, an error
about the new spelling only. Since round 35 a pair may hold a fourth key, `unreachable`, and then
reads by the rules below; since round 36 it may hold `silent` instead of `shows` and `where`.

The checker compares `shows` as it compares a quoted span — rules 1 and 3 — with one difference:
every line counts, whatever its length. The floor of rule 4 exists to tell a message from a button
quoted beside it, and `shows` is the line by declaration, so «Failed» and «failed!» are one line
here; a line with no word left after rule 3, such as a lone `✓`, is compared as rule 1 leaves it. A
list compares as the set of its lines (rule 5): the same two lines in another order are one
outcome, and one of them alone is another. The key lives beside the quoted one, so a pair and a
text value that quotes that line and no other span of two words compare equal: a map half rewritten
into pairs still reports the line it shares.

`where` is not compared, and neither is `note`. The same words under the title and in the status
line tell the user the same thing — the text example before rule 1 reports them as one warning,
and the user who must give consent is told to try again wherever the sentence stands. A place also
has more spellings than a line: a selector with quotes or without, a strip named by its colour.
Compared, two spellings of one place would split a group — the silence round 28 measured. Nothing
checks `where` yet; it is the reader's address on the screen, and a check against the screen's form
contract is a candidate for a later round. `screen` and `control` are addresses too, and since round
31 they are compared with the form contracts that call the card (§7.5).

Round 30 rewrote the refusals of a pilot catalogue as pairs, 220 values in 44 cards, the old text
of each kept as its note. No group was lost: 33 stayed as they were, 10 grew, two merged into one,
and 3 appeared — 129 outcomes in groups became 161. 25 of the 32 were refusals whose values pointed
at another outcome's line in prose — "the same banner as unauthorized" — nearly all of them
unreachable from the screen; the rest were lines quoted beside other words, and the outcomes those
pointed at. Two limits stayed:

- **An outcome that shows one line or another** — by the screen it was opened from, or by the
  server's reason — stays in prose: a list says every line is shown. 9 of the 243 refusals.
- **An outcome with no line** — a panel that closes, a refusal swallowed, a button that is off —
  has nothing for `shows`; prose or null said it, and since round 36 a pair says it (below). 14
  of the 243.

**What the screen cannot reach, and what it shows alike on purpose (round 35).** Two things a card
can now say about its groups instead of leaving them to prose.

An outcome **this screen cannot reach** — the screen is shown only to those the server would let
through, the control is off whenever the outcome could come — is a pair whose `unreachable` holds
the reason:

```yaml
covers_outcomes:
  forbidden:
    unreachable: the list is shown only to editors, by the same claim the server checks
    shows: Could not archive the item — try again   # optional: what the screen would show
    where: "[data-field=list-error]"               # optional
    note: the guard and the claim it reads
```

- `unreachable` is text and never empty. Beside it a pair may keep `shows`, `where` and `note`,
  each text and never empty, and nothing else; anything more, or less, is `malformed_outcome_pair`.
- `shows` and `where` are optional here: they tell the reader what the screen would show if the
  outcome came, and they are not compared. Such an outcome is in no group; the outcomes that share
  its line form their group without it.
- It is not `outcome_unshown`. Null keeps what it meant — an outcome that can come and is not shown —
  and its warning.
- An outcome is reachable or not as a whole: `unreachable` on one line of a list is
  `malformed_outcome_pair`.
- An outcome reachable only by an address typed into the browser is reachable.
- The checker does not judge the reason; the card is where the claim becomes visible. The summary
  counts these outcomes, so the debt is a number, not prose.

A **group shown alike on purpose** is named beside the map, on the interface, with its reason:

```yaml
ui:
  covers_outcomes: { … }
  same_line:
    - outcomes: [unauthorized, forbidden]
      reason: every refusal sends the editor back to the list, and the list says why on reload
```

- An entry names two or more outcomes of `covers_outcomes`, each once, and holds a reason that is
  text and never empty. Only outcomes the screen shows can be shown alike. An entry that names a
  null or an unreachable outcome, an outcome the map does not hold, or one another entry already
  names is `malformed_same_line`; so is a `same_line` that is not a list of such entries, or one on
  an interface with no `covers_outcomes` map. A malformed entry accepts nothing.
- An entry accepts a group only when it names exactly the group's outcomes, in any order. A group
  that has grown — a third outcome now shows the line — or split is reported again as
  `outcomes_indistinguishable`, and the entry that no longer names a group is reported as
  `same_line_unmatched`, a warning: the field silences the group it names, and no other.
- The summary counts the groups accepted.

`validate` prints one line before its summary when a run declares either —
`declared: N outcome(s) unreachable from their screen, M group(s) shown alike on purpose` — and no
line when it declares neither, so a run without the two fields reads as under 1.10.

Round 35 measured a pilot catalogue of 114 cards: of 180 outcomes in 53 groups, 69 were called
unreachable in prose, and 12 groups had at most one reachable outcome left — reported for nothing a
user could see. The label for a group on purpose came with a caution of its own. Round 24 moved
from an intent nobody measured, `none_by_design`, to a measured absence, `none_unexplained` (§5.4);
and in 34 of the 41 groups left on that catalogue an expired sign-in shares its line with other
refusals — a question for the screen, not for the card. The reason makes an entry reviewable; it
does not make the group right.

What the round rejected matters as much as what it added. The measurement showed outcome handling
is not located in "the screen": the control sat in one component, the error policy in a shared
store, and the success label was rendered from a state field computed offline as well. So there is
no screen-card to write and no page→forms→api hierarchy to model — a screen is an *interface of an
operation*, and a page with ten forms is ten cards each naming its own control. The page is an
address, not an entity.

**What the screen keeps silent about on purpose (round 36).** An outcome can reach the screen
and the screen can show nothing about it: the refusal is swallowed, a row leaves a list that
reloads, a panel closes on its own. Until this round the card could only write null and carry
`outcome_unshown`, with the reason in prose beside it, where nothing reads it. A pair whose
`silent` holds the reason says it where the warning was:

```yaml
covers_outcomes:
  not_found:
    silent: the row of an item that is gone leaves the list when it reloads
    note: the list reloads after every archive, whatever the server answered   # optional
```

- `silent` is text and never empty. Beside it a pair may keep only `note`, text and never empty:
  a screen that shows nothing has no line to quote, so `shows` or `where` beside `silent` is
  `malformed_outcome_pair`, and so is any other key, `unreachable` among them: an outcome the
  screen cannot reach and one it keeps silent about are two claims, and a pair makes one.
- It is not `outcome_unshown`, and it is compared with nothing: two outcomes kept silent for one
  reason are no group, since the reason is what the card records, not what the user reads.
- An outcome is kept silent as a whole: `silent` on one line of a list is
  `malformed_outcome_pair`. A `same_line` entry that names it is `malformed_same_line`, as for
  null and `unreachable` — what the screen does not show it cannot show alike.
- **A silence nobody has decided stays null.** `silent` is for a silence someone chose. An
  outcome the screen says nothing about because nobody has asked yet keeps null, and its warning
  is what remembers the question. The checker does not judge the reason, as it does not judge
  `unreachable`'s.
- The summary counts these outcomes. When a run keeps any silent, the `declared:` line ends with
  `, K outcome(s) kept silent on purpose` and is printed for them alone too; a run without
  `silent` prints what 1.11 printed.

Round 36 measured the catalogue of round 35: 23 outcomes written as null, in 9 cards. 10 said in
prose why the screen stays silent — 6 a refusal swallowed, 1 nothing to show, and 3 waiting for
a decision nobody had made yet; 13 gave no reason the round could check, 9 of them no word at
all. The 3 that waited are why null stays as it is: written as `silent`, they would have answered
a question for whoever had not answered it.

This section first said that `silent` fits 7 of the 23 and that 3 cannot come at all. Both numbers
were read off the prose, and the code of the screens corrected them in December 2026: 17 were
places where the screen should have said something and did not, 5 were silences someone had
chosen, and 1 its owner decided then. So `silent` fits 6 of the 23, and none is `unreachable`. A
null turned out to be a question about the screen three times out of four.

**What the screen showed before the press (round 37).** An outcome can come and the screen can go
on saying what it said: a task is handed over, and the status line still reads «ready to hand
over». Null would say that the screen shows nothing, and a pair would say that the user reads the
line; both are true and neither says that it was there already. `before`, beside
`covers_outcomes`, holds what the screen shows before the press, in the places where the outcomes
will be told:

```yaml
ui:
  transport: ui
  screen: TaskPanel
  control: button[data-action="hand"]
  before:
    shows: The task is ready to hand over
    where: "[data-field=status]"
  covers_outcomes:
    handed:
      shows: The task is ready to hand over       # outcome_unchanged
      where: "[data-field=status]"
    not_found:
      shows: This task is gone
      where: "[data-field=status]"
```

- `before` is a pair `{shows, where, note?}`, or a list of two or more. It stands on the interface
  and not on each outcome, since the screen before the press is one for all of them.
- An outcome whose **every** line was already there is `outcome_unchanged`, a warning: the user
  cannot tell that anything happened. One new line is enough. Lines are compared as between
  outcomes — the words of a pair, or the kept quoted words of a text value — and `where` is not
  compared; a text value that quotes nothing has nothing to compare.
- A screen that stays as it was on purpose is written as `silent`, with its reason.
- Anything else in `before`, or `before` without a `covers_outcomes` map, is `malformed_before`.

**`responses[]` is every status the operation can return** — success, each outcome, and every
code named by an `on_violation`. Not "the interesting ones": a list that is allowed to be partial
cannot be compared with anything, and a field nobody can be wrong about is a field nobody
maintains.

This definition was missing until round 7, and its absence had already cost something. The
reference example in `examples/library/` declared `responses: [200, 403, 409, 412]` while one of
its own steps returned `500`. The card contradicted itself, in the document used to teach the
format, and nothing noticed because nothing compared the two lists. Undefined fields do not rot —
they also cannot be checked, which is the same statement seen from the other side.

**`parameters[]` — what the operation does to what it was sent.** Not every parameter means what
it appears to mean, and the gap is invisible in the response:

```yaml
parameters:
  - name: take
    handling: clamped
    range: [1, 100]
    note: A caller asking for more receives the maximum, and is not told
  - name: tenant
    handling: decorative
    note: The real tenant comes from the caller's identity; this is for readable URLs
```

`handling` is one of `clamped` · `defaulted` · `normalised` · `decorative`, and all four make the
same statement: **what you sent is not what was used.** The reason to write it down is not
tidiness. A caller who asks for 5000 records, receives 100, and is told nothing will conclude the
data ran out — and a card that stayed silent let it happen.

`quota` does not cover this: it is about how often you may call, not about what happens to what
you sent. Validation is not one of the four kinds, because validation *rejects*, and a rejection
is already a violated step with an error code.

**Checked:** a parameter declared `decorative` must appear in the interface's `path`, or the
declaration describes nothing (`decorative_parameter_not_in_path`).

**`source` is a human aid and must never be load-bearing.** It names a path, optionally followed
by `:line` or `#Symbol` — `src/a.ts`, `src/a.ts:12`, `src/a.ts#Checkout` — and no checker may rely
on either suffix. Prefer the symbol. A reader opening the file is glad of a line number, but a line
number is invalidated by any insertion above it, and it fails *silently*: the reference keeps
resolving, to the wrong line — issue #12 found one that had drifted about 110 lines. This is the
same failure as renumbering steps (§5.3), one field over. Until 1.3 the schema demanded a line
number in `steps[].source`, against this paragraph (issue #12); every `source` now takes all three
forms.
`#Symbol` is a spelling of `source` fields only: `maturity_evidence.implemented` (§5.2) and
`variant_of.shared` (§5.2e) name a path, optionally `path:line`, and a checker strips only the
`:line` there.

#### Comparing paths

Two lists of routes that describe identical behaviour will not match textually, so a checker
normalises before comparing. These rules are specified rather than left to each implementation —
otherwise a card that passes one checker fails another, which is the disease the conformance
corpus exists to prevent.

| Difference | Rule |
|---|---|
| Parameter syntax — `{copyId}` · `:copyId` · `<copy_id>` | every parameter becomes a positional placeholder: `/copies/{}` |
| Parameter naming — card says `{copyId}`, code says `{id}` | compare **shape**, not names; names are documentation, not identity |
| Trailing slash | stripped |
| Method case | upper-cased |
| Mount prefix | the compared path is the final one, as served |
| One handler, several methods | one entry per method |

⚠️ Shape comparison has a cost, stated here rather than discovered during a debugging session:
two genuinely different routes can share a shape — `/exports/{}` for a report and `/exports/{}`
for a job. Where that happens the checker cannot tell them apart, and the card must disambiguate
by method or by carrying the literal segment. This is a limit of the mechanism, not a defect in it.

**Per-transport overrides.** When an operation is reachable through more than one transport, the
rules may differ — the same write may be unthrottled over REST and rate-limited over RPC.
`quota`, `concurrency` and `actors` may be overridden inside a specific interface; the top-level
value is the default.

`contract_version` records what is promised outward. When versioning lives in a media type rather
than in the path, this field is the only place it is visible.

### 5.8 Data, provenance, reversibility

| Field | | Meaning |
|---|:--:|---|
| `data.entities` | ⬛ | Tables / entities the operation touches. An EXPLICIT empty list means «touches no storage at all» (a build-stamp endpoint reads process configuration, not records) — required so nobody forgets the question; empty is an answer (issue #2) |
| `data.fields_touched` | ⬜ | Specific fields |
| `data.migrations` | ⬜ | Migrations the operation depends on |
| `provenance` | ⬛ | `{ activity_kind: <kind>[, records_only: true] }` or `none`. `none` = nothing recorded AND nothing changed; `records_only: true` = the audit entry is the operation's ONLY write — the read that records who asked. Issue #1 measured the gap: the compliance read had to pick between two lies |
| `reversibility` | ⬛ | `{ reversible_via: <id> }` · `reversible` · `irreversible` · `not_applicable` |
| `sensitivity` | ⬜ | `{ response_contains_secret, disclosure, storage, logging_rule }`. `disclosure` ∈ `one_time` · `repeatable` · `never` |
| `consumer_boundary` | ⬜ | `{ owner, our_role, adr }` — when the scenario belongs to another system |
| `taxonomy_refs` | ⬜ | Links to business concepts / a controlled vocabulary |
| `adr` | ⬜ | Decision records that justify the operation. The one link from *why* to *what implements it* |

> **Why `reversibility` is required.** An irreversible operation needs different UX (confirmation),
> a different test (the guard) and often a different permission. Without an explicit field, telling
> a hard delete from a soft retire requires reading the implementation.
>
> **And why `not_applicable` had to exist.** An operation that produces no effect has nothing to
> reverse. Until round 7 the enum offered no true answer for a read, so both read-only cards in
> this project said `reversible` — which answers a different question than the one asked. Neither
> author was careless; the field is required, and the format supplied nothing true to put in it.
> **A format that demands an answer must offer one that is true**, or it manufactures the exact
> falsehood it exists to prevent. Claiming `reversible` on an operation that writes nothing is now
> a warning (`reversibility_overstated`).
> A null transition alone does not make an operation read-only: when `mutates` names the fields
> written, the operation did something, and `reversible` is a claim about it, not an overstatement
> (round 21 — the card for logging a set).
>
> **`reversible_via` may name the card itself.** An operation that undoes itself — a PATCH sent
> again with the values it replaced, a reorder sent back in the old order — is reversed by the
> same operation, and its own `id` is the true answer. It is a description, not a loop: the card
> is described, so `undescribed_counterpart` does not arise. Round 25 met such cards — patches of
> an exercise and of a pass's header, reorders — and this document said nothing about them.
>
> **Why `sensitivity` matters.** An operation that returns a secret once states one rule for three
> consumers at the same time: the UI must not show it twice, the gateway must not log it, the test
> must not print it.

### 5.9 Tests and gaps

```yaml
tests:
  - id: <TestClass.TestName>        # ⬛ a real name, not an aspiration
    covers: <step-id | [step-id,…]> # ⬛
    level: unit|integration|ui|contract   # ⬛

coverage_gaps:
  - step: <step-id>
    gap:  <what is missing>
    kind: unwritten|harness|unreachable   # ⬜ why it is missing; default unwritten
```

`coverage_gaps` is a human judgement. A step with no entry in `tests[]` and none in `coverage_gaps`
is `step_unproven` (§7, check 2); nothing writes the gap line for the author.

**Why the proof is missing** (round 26). "No test" hid three different situations, and a gate
counting them could not tell work that is simply undone from work that cannot be done:
`unwritten` — a test could be written today (the default); `harness` — the test needs a change to
the test host first (a stub that cannot fail, a store replaced by one that refuses every write);
`unreachable` — the branch is a guard nothing outside can trigger (a random id colliding). Check 2
counts the three apart in its summary. The kind is the author's claim about the gap, like the gap
text itself; a checker cannot confirm it, only keep it visible.

**What a gap means.** A gap names a *specific* missing proof, not the absence of all proof. A step
may legitimately carry both a passing test and a gap — "there is a UI test, but nothing asserts the
secret stays out of the logs" is one sentence describing both. A checker therefore cannot decide
whether a gap is still true; the text is prose, and prose is for the reader.

**Two shapes of `tests[].id` are permitted**, because test runners disagree about what identifies
a test:

```
CheckoutTests.blocked_member_cannot_borrow          class-and-method
CirculationDesk.test.tsx:shows_reason_when_blocked  file-and-name
```

A checker resolves an id against a test report by matching, in order: `classname.name` exactly;
then the bare name; then, for the file-and-name shape, the name with the file part used only to
disambiguate. Matching is always on the whole id, never a substring — a checker that guesses is a
checker that lies. **An id matching several report entries — a parametrised family — is satisfied
only if every one of them passes.** One green case out of five is how coverage becomes decorative.

---

## 6. Keeping cards honest

1. **Cards are written from measurement, not memory.** Every `source` is verified by opening the
   file. A card written from recollection is the artifact that teaches falsehood.
2. **`id` and step ids are immutable.** Renaming means a new operation plus `deprecated` on the old.
3. **`maturity` never outruns evidence.** `tested` requires a non-empty `tests[]`; `in_production`
   requires a recorded environment.
4. **A card disagreeing with the code is a defect of the card** until proven otherwise. Even when
   the workflow is specification-first, a card must describe what the system *is*, and mark the
   intended difference explicitly.
5. **Withdrawn decisions get a tombstone on the line**, not a deletion.

**A run that validated nothing is not a pass** (round 29, issue #14). `validate` given a path that
yields no card and no contract — a config file, an empty directory, a directory of plain
Markdown, a `.md` without front matter — used to print `0 error(s)` over an empty set and exit 0,
so a gate pointed at the wrong path stayed green. Both implementations now refuse such a path by
name, with exit 2, and send a config file to `check`, which reads it — written as plain YAML or
fenced like front matter. A collected `.op.md` or `.contract.md` whose front matter cannot be
read — a line above the opening `---`, no closing `---`, YAML that does not parse, a list where
the fields belong — used to drop out of the count in silence. It is now counted and reported as
`missing_required_field`, an error, with its cause. Such a file carries none of the required keys
§8 freezes, so a validator that skipped it was accepting what this document already forbade. A
byte-order mark before the opening `---` decides nothing, in either implementation. A collected
entry that cannot be opened at all — a link that leads nowhere, a file without read permission —
is the same case (tools 1.4.2): `validate` counts it as `missing_required_field` with the cause
"cannot be read — …", and `check` stops with exit 2 and its name, since no check can pass over a
card it did not read. Two cards — or two contracts — with one id stop `check` the same way (tools
1.5.1), naming both files, as they stop `validate` since 1.4.3: kept by id, the second replaced
the first, and `check` judged one of them without a word. And `check` reads a field only in the
type the format gives it, as `validate` does: a value of another type is absent to the checks,
and `validate` names it.

**How the text is read (v1.6).** Front matter, the config and the corpus manifests are YAML 1.2
with the core schema, and both implementations read them with one parser: the Python prototype
runs a port of the one the reference reads with (`yaml` 2.9.0). A value is the same text in both,
and a refusal is the same words at the same line and column — until tools 1.5.2 the prototype
read YAML with a 1.1 scanner, which refused a tab after a colon, a raw U+2028 or NEL in an
unquoted value and a tag it did not know, took a CR alone for a line break, and worded its
refusals its own way. A tag outside the core schema — `!!set`, `!!binary`, `!!timestamp`,
`!foo` — leaves the value as it reads untagged; the 1.5 reference made a set, bytes or a date of
the first three, and its rules read each of them as a map. Four things YAML can write and a card
has no use for are refused as front matter that is not valid YAML, in the same words in both:

- a collection used as a map key — the schema validates JSON, where a key is text; the 1.5
  reference wrote the collection out as YAML and used that as the key;
- an alias inside the node it names (`&a [*a]`), a value that contains itself;
- half of a surrogate pair in a string (`"\uD83D"`), which is not a character — the whole pair,
  `"\uD83D\uDE00"`, is one, as is `"\U0001F600"`;
- collections nested deeper than 64 levels, the front matter itself the first of them. JSON lets
  an implementation limit the depth (RFC 8259 §9); the 1.5 tools refused only where the runtime's
  stack ran out, the reference past 700 levels and the prototype, with a traceback, past 400.

Text is cut and matched as JavaScript does it, in both: a value is trimmed of JavaScript's white
space — U+FEFF is, U+0085 and U+001C–U+001F are not — a line number after `:` is the digits 0–9,
and `*` in a family pattern (§7.5) runs to no line terminator.

**A value a comment cut short (round 38).** ` #` starts a comment in YAML, and cards refer to tickets
by number:

```yaml
note: Agreed on ticket #517; the plan no longer counts it     # the reader gets "Agreed on ticket"
```

The file reads well, the value ends in the middle of the sentence, and no rule can see it: the rules
read values. `validate` reads the text as well and names the field, its line and the number:
`value_cut_by_comment`, a warning, on cards and on form contracts. It speaks of an unquoted value with
` #` and a digit after it on the same line, a value the comment took whole included (`note: #517 …`
is null). It is silent about a value in quotes or in a block, where `#` is text; about a number, a
boolean, a list or a map, which end where they end; about `design.md#12`, where no space stands before
the `#`; and about a comment written with a space, `# 12 more to go`. Put such a value in quotes or in
a block (`>-`).

---

## 7. The checks

The format only pays for itself with an automated checker. There are six checks: check 4 is §7.4,
check 5 is §7.5, check 6 is §7.7, and §7.6 says which of them a repository runs. The first three
are invariants (§7.1–7.3):

1. **No wild endpoints** — every route in the code is declared by some card.
   The checker does not read the code to learn this. The checked repository states what it
   registers, in a **route inventory** ([`schema/route-inventory.schema.json`](schema/route-inventory.schema.json)),
   and the checker compares sets. A runtime dump of the framework's own route table is the honest
   way to produce one: it cannot disagree with what the application serves, and it is immune to
   routes generated from a template — which is where the two obvious designs, a marker in the code
   and a static parser, both fail. The reasoning is in
   [`design/route-conformance.md`](design/route-conformance.md).
   Routes that are deliberately not operations — health probes, metrics, generated documentation —
   are excluded in [`usedesign.config.yaml`](schema/config.schema.json), and every exclusion states
   a reason and reports what it hid. An exclusion nobody had to justify is one nobody revisits.
   An exclusion's `path` is matched as one segment of a `cards:` pattern matches a name (tools
   1.5.1): `*` and `?` do not cross `/`, `?` is one character, `[` and `]` are plain, letter case
   counts — `/docs/*` hides `/docs/a`, not `/docs/a/b`.
   A declared route ABSENT from the inventory splits by the owners' maturity (issue #3, filed
   from the first outside pilot): every declaring card below `implemented` →
   `route_not_yet_served`, a **warning** — designed ahead of the code, the format's own
   contract-first flow, counted separately in the summary; otherwise `phantom_route`, an error.
   A check that is red by construction gets ignored, and the real phantom then arrives in a
   report nobody reads.
   An application without HTTP states its commands the same way (round 37): an inventory entry
   `{ method: IPC, path: <the command's name> }` is held against the `command` of the cards'
   `ipc` interfaces (§5.7) by the rules above, exclusions with `method: IPC` included, and the
   summary counts commands apart from routes. An `ipc` interface without `command` is
   `incomplete_ipc_interface`, as an `http_rest` one without a path is
   `incomplete_rest_interface`.
2. **No unproven steps** — every step is covered by at least one test that **exists, ran, passed
   and was not skipped**, or appears in `coverage_gaps`. A step a variant inherits (§5.2e) is
   covered by the original's own passing tests, and only once the variant is wired. A step with
   `short_circuit` (§5.3) is proven as any step is, by a test of its own — the one that takes the
   short path.
   A card naming a test proves nothing on its own: the test may have been renamed last spring, or
   skipped since it started flaking. The checker consumes a **JUnit XML report** from the run being
   checked — the format already exists, so unlike the route inventory nothing new is invented, and
   nothing is executed by the checker itself. A skipped test is an error and a *louder* one than an
   absent test: it keeps its name in every report, so name-matching alone would confirm a step
   nobody has exercised in months. Without a report, this check is reported as **not run**, never
   as passed, and the step-level finding degrades to a warning.
   The unproven steps of one card are one finding, `step_unproven`, that names them all (round 37):
   24 cards written ahead of their tests printed 97 lines, and the 11 about what the user reads
   stood among them.
   A test id is matched **exactly** — as `classname.name`, or as the bare `name` — before any
   shape heuristic (`file:name`, `Class.method`) is tried. Issue #9 measured the cost of the other
   order: a heuristic consulted first split every name containing a colon at that colon, and a
   fully proven card was reported as unproven — with the tempting "fix" of deleting the proof.
   ⚠️ **A green test run is not a fresh report.** Most runners write JUnit only when asked
   (`--reporter=junit`, `--logger junit`); a plain green run leaves yesterday's file in place, and
   the check then judges the previous witness. Re-take the report after every change you measure.
   ⚠️ **Freshness is procedural, not mechanical.** A report from three commits ago will happily
   confirm a step whose code changed this morning. Run the check in the same CI job as the suite,
   on the report that job just produced. No checker can enforce this, which is exactly why it is
   written down. Reasoning: [`design/step-coverage.md`](design/step-coverage.md).
3. **No inflated maturity** — the claimed level is backed by the evidence it requires.
   Three claims of different natures (§5.2), checked differently: the `implemented` path must
   exist in the repository; `tested` and above must have a named test that passes in the report;
   `deployed` cannot be verified at all, so it **expires** — dated, it goes stale after a horizon;
   undated, it is reported as a claim that can never be re-examined. Both are warnings: a checker
   that fails a build for a claim being *old* is a checker somebody switches off.
   Reasoning: [`design/maturity-evidence.md`](design/maturity-evidence.md).

Without check 3 in particular, cards drift into aspiration within a couple of months.

**Where the schema stops and the checker starts.** A schema validates *form*: that a field is
present, that a value is one of a set, that claiming `in_production` names an environment. It
cannot validate *meaning* — nothing stops `tested: "planned for Q3"` from satisfying the rule
that a tested note exists. That gap is not a defect to be patched in the schema; it is the
boundary. Confirming that a card's claims match reality — that its listed tests exist and pass,
that its routes are the routes the code registers — is the checker's job, and it is the reason
the work sits in the checker rather than in a schema made ever cleverer.

---

### 7.4 Check 4 — no imagined storage

The same shape as check 1, one layer down. The storage says what it is — which stores exist, what
they are keyed by, which secondary indexes they carry — and the cards are compared with that.
Nothing reads a repository class, an ORM mapping, or a migration file.

```yaml
data:
  entities: [request]          # the logical noun, unchanged
  storage:
    - store: sample-requests-*      # a PATTERN, never a literal name
      keyed_by: [RequestId]
      via_index: gsi-owner-status   # naming one promises that removing it breaks this operation
```

**`store` is a pattern because store names carry their environment.** A card naming
`…-dev` is true in one place and false in every other, and the checker would either bless the lie
or fail the honest card, depending on which dump it was handed. The pattern is matched as an
exclusion's path is (§7, tools 1.5.1): `*` and `?` inside the name, `[` and `]` plain, case counts.

| Finding | Means |
|---|---|
| `unknown_store` | the card names a store the storage does not have |
| `store_key_mismatch` | the claimed key is not the store's key |
| `unknown_index` | the index the operation depends on is gone — the ordinary failure, since dropping an index is a cost decision taken far from the card |
| `undescribed_store` (warning) | a store no card accounts for — the mirror of a wild endpoint |
| `storage_inventory_missing` | the check **cannot run and is not considered passed** |
| `storage_inventory_empty` | no stores at all — almost always a failed dump |
| `storage_inventory_malformed` | the file is not what its schema says it is (§7.8) |

**What this check deliberately does not do: verify which fields an operation writes.** A
schemaless store declares its keys and indexes and knows nothing about the rest, so checking
`fields_touched` against it would be a promise the storage cannot keep — and a check that cannot
fail is not a check. This is stated rather than left implicit because `fields_touched` and
`migrations` sat in the format for eleven rounds, unfilled and unchecked: fields nobody could be
wrong about, which §5.7 says nobody maintains. They remain prose.

The measurement that produced this check is worth recording. Before it, `data.entities: [request]`
was the whole of what a card said about storage — one logical noun, true by construction. The
first run against a real system found nine stores of which **none** was accounted for by any card,
and writing four honest claims immediately revealed that publishing an item touches **two** stores,
not the one the card had named for months.

### 7.5 Check 5 — the form matches its contract

The first check whose reference is **authored rather than measured**. A *form contract*
(`usedesign_form: 1`, schema `form-contract.schema.json`) states what the owner decided a screen
must show, per entity state; a *form inventory* (`form-inventory.schema.json`) states what the
rendered screen actually carries — produced by rendering the real components in a test, never by
parsing their source. Check 5 holds the two against each other, both ways.

```yaml
usedesign_form: 1
id: sample.workout.session-nav
screen: SessionNavPanel
entity: workout_progress        # the state vocabulary is the entity's, computed from its cards
presents:
  - field: session-summary      # the machine anchor: a data-* marker the rendered screen carries
    shows: итог — статус, подходы, тоннаж
    when: [finished, partial, abandoned]
controls:
  - control: finish-progress
    calls: sample.progress.finish
    shown_when: [active]
removed:
  - control: clear-progress     # a decision is only real while something enforces it
```

| Finding | Means |
|---|---|
| `element_missing` / `control_missing` | the contract is ahead of the code — the product's TODO list, printed by every build |
| `form_state_missing` | a line names a state the inventory never rendered, so nothing was compared there. A warning for a line with `at_least: 0`, which requires nothing in any state (round 37) |
| `optional_never_rendered` (warning) | an anchor with `at_least: 0` is in no state at all — a name misspelt would read the same (round 37) |
| `control_out_of_state` | a control leaked outside its `shown_when` |
| `field_out_of_state` (warning) | an element with a `when` is rendered in a state outside it — the same leak for elements, checked since round 26; a warning because it is a new check over a field 1.0 already had (§8) |
| `removed_control_present` | a control the owner removed came back |
| `shown_when_conflicts_transition` | the contract shows a control in a state its operation (for a chain, its first) cannot depart from — the reference here is the **card**, so the form and the screen can drift together and still be caught |
| `form_screen_not_in_card` (warning) | a card that describes screens describes none that a contract's control calls it from, and one of them reads as a slip for it — a screen misspelt on one side (round 31; tools 1.7.1) |
| `form_control_not_in_card` (warning) | the card describes the screen, and no `control` there names the contract's control as a word of its own (round 31) |
| `form_calls_mismatch` (warning) | pressing the control sent other operations than its `calls` names, or in another order — the reads it does not name left out; `calls: null` with a write sent too (round 33). `calls_mismatch: error` in the config makes it an error for a repository that has decided a control must send what its contract says (round 34) |
| `form_recorded_call_undescribed` (warning) | pressing the control sent an operation no card describes — a read cannot be told from a write (round 33) |
| `member_out_of_group` | the seating chart is wrong: a member renders outside its contracted group — judged only against an inventory that records containers |
| `group_missing` | a group's anchor exists only in the contract; nothing renders it |
| `form_screen_missing` | the contract's screen is absent from the inventory — nothing rendered it |
| `form_uncontracted_screen` (warning) | the opposite drift: a screen renders and no contract describes it — not judged element by element, since contracts are opt-in per screen, but no longer silent (round 26). `uncontracted_screens: error` in the config makes it an error for a repository that has decided every screen must be described |
| `form_not_yet_built` (warning) | the screen is absent and the contract says `maturity: designed` — written ahead of the code, expected; counted separately in the summary |
| `form_maturity_stale` (warning) | the screen renders but the contract still says `designed` — the contract is behind the code; compared in full all the same |
| `undescribed_element` (warning) | rendered, accounted for by nobody — the mirror of a wild endpoint, and the queue of decisions the owner has not made yet |
| `form_inventory_missing` | cannot run, **NOT considered passed** |
| `form_inventory_malformed` | the inventory lacks `usedesign_form_inventory: 1` or `produced_by`, its `calls` is not a map of control → list of ids (round 33), or the file is otherwise not what its schema says it is (§7.8) |

Check 5 is opt-in through `forms:` in the config: a backend repository has no forms and its
silence is not a failure. What it deliberately cannot see, stated rather than discovered:
**content** (that the summary includes tonnage — the anchor is visible, the text is not) and
**behaviour** (that "next" opens strictly the next one) — both belong to ordinary tests, and the
contract carries them as prose for the human who writes those tests.

The measured rule behind `shown_when`: a control is available exactly in the states of the called
operation's `data_transition.from`. Two screens, zero exceptions, before it was written down.
When `from` is a set, every `shown_when` state must belong to it and at least one must; `from:
any` and `from: none` switch the rule off — `any` being the honest word for an operation that
does not check where it departs from.

**A chain behind one button** (round 27). Some controls run several operations in a row — a
draft's «save as plan» renames it, then publishes it; «start» does both and then starts a pass.
`calls:` names the chain in call order:

```yaml
  - control: start-now
    calls: [demo.draft.seal, demo.draft.publish, demo.pass.start]
    shown_when: [draft]
```

The shown_when rule reads the **first** operation: the chain departs from where its first step
does, and every later step departs from whatever the step before it left — a state the screen
does not show. Every operation of the chain must still be described by a card;
`form_calls_undescribed` names a missing one with its place in the chain. A list names two or
more operations: a list of one is a string wearing brackets (the round 18 reason for refusing a
one-element `from` set), an empty list says nothing `null` would not, and an entry that is not
an id names no card — all three are `malformed_calls`.

**One button, different operations** (round 37). A form's «save» adds a record in one state and
edits it in another. A list would call that a chain, so the only way to write it was to describe
one screen as two. `calls:` may name the operation state by state:

```yaml
  - control: save
    shown_when: [adding, editing, reading]
    calls:
      adding: demo.record.add
      editing: [demo.record.revise, demo.record.publish]
      reading: null
```

The keys are the states of `shown_when`, every one of them and no other, two or more; a value is
what `calls` holds elsewhere. Anything else is `malformed_calls`: a state misspelt, or left out,
must not read as "calls nothing". Every rule about `calls` then reads each entry in its own
states — the shown_when rule, the card that describes the operation, the screen it names, and what
pressing the control sent — and a finding names those states. The summary counts the control once.

**Grouping by purpose.** A contract may carry `groups:` — how the owner groups the screen:
headers, footers, tables, toolbars, menus, and which elements and controls sit in each. Array
order **is** the group order (a separate order key would be a duplicate that drifts); membership
is to the **nearest** group — a flat model, not a tree, twice refuted by measurement. A group's
anchor may coincide with a `presents` field: a container that itself shows content, which is how
real headers measure.

Membership is **verified** when the inventory carries `within`: for each anchor, the containers
it actually rendered inside — the full ancestor chain of container anchors, all instances
merged. The chain, not the nearest parent, deliberately: a flat contract may name any level,
and intermediate undescribed containers must not read as misplacement. An older inventory
without `within` leaves membership **not judged, never failed** — absence of the measurement is
not evidence. The very first container-aware inventory refuted its own contract: `add-set` was
contracted into the footer off a line of source, and measured living only in the set table —
that branch of the footer never renders. The checker's first catch was its author.

```yaml
groups:
  - group: session-foot
    role: footer            # header | footer | section | table | list | toolbar | menu
    contains: [main-progress, finish-progress, finish-error]
```

**Designed ahead of the screen.** A contract may say `maturity: designed` — written before the
screen exists, the format's own recommended order of work (issue #8, the forms twin of issue #3).
Then a screen absent from the inventory is `form_not_yet_built`, a warning, not the error a
vanished screen earns. Routes borrow their maturity from the card that declares them; a form
contract has no card to borrow from — and a frontend-only repository (`checks: [5]`) has no cards
at all — so the flag is explicit. It cannot go stale silently, which is the objection to any
hand-flipped flag: the day the screen renders, the contract still saying `designed` is reported
as `form_maturity_stale`, and compared in full all the same. Two values, not the card's six —
a contract has no evidence axis beyond "does the screen render". Absent means `implemented`.

Its `calls` are read all the same (round 29, issue #13). Until then a contract written ahead of
its screen stopped at `form_not_yet_built`, and an operation it named that no card described
passed `validate` and `check` alike — reported first on the day the screen rendered, after the
code had been built against the typo. Now, when the config declares `cards:`, a `calls` entry no
card describes is `form_calls_undescribed`, and a control shown in a state its operation cannot
depart from is `shown_when_conflicts_transition`. Before the screen exists both are **warnings**:
a new check over fields 1.x already had arrives as a warning (§8). On the rendered screen the
conflict stays the error it was. Before the screen exists, a config without `cards:` gives
nothing to compare against, and the contract earns `form_not_yet_built` alone; `cards: []` is a
declared glob that matched nothing, `no_cards_found` (§7.6). The rendered screen is compared as
it was in 1.3, `cards:` or not.

**The card names the screen that calls it** (round 31). A contract's `calls` says which operation a
control runs; the operation's card says, in each `ui` interface, which screen calls it and from
which control (§5.7). Until round 31 nothing compared the two: a pilot's backend author broke one
card on purpose — its screen by a letter, and a control's name — to prove a check they were about
to rely on, ran `validate` over the cards and the contracts together, and read no finding. Now a
card that describes screens — one interface with `transport: ui` or more — names the screen of
every contract whose control calls it:

- an interface whose `screen` is the contract's `screen`, letter for letter, or — when one of the
  card's screens reads as a slip for it — `form_screen_not_in_card`, which lists those screens. A
  slip is the same name in another letter case, or a name two letters off or fewer, counted by code
  point once letter case is set aside (tools 1.7.1): `SessionPanl`, `SesionPanl` and
  `SESSIONPANEL` for `SessionPanel`, not `SesionPnl`;
- among those interfaces, a `control` that names the contract's control as a word of its own — no
  letter, mark, number, `-` or `_` touching it on either side — or `form_control_not_in_card`.
  `button[data-action="finish"]` names `finish`; `finish-all` and `finished` do not.

Every operation of a chain is compared, and the warning names its step. Both are warnings wherever
the comparison runs — `validate` over cards and contracts together, check 5 with `cards:`, a
contract designed ahead of its screen or a rendered one: a new check over fields 1.0 already had
(§8). What is left out is left out on purpose:

- **A card that describes no screen** is not held to it: its author has not reached the screens
  yet, and the card is behind, not wrong. None of the 16 cards this repository's check-5 corpus
  runs against describes a screen; without this exception every one of them would have warned.
- **Another naming** of the screens is not compared (tools 1.7.1). A second product names a screen
  for a person in its cards — `Account`, `Catalog` — and by its component in its contracts —
  `AccountPage`, `CatalogPanel`. Tools 1.7.0 compared them letter for letter and gave 113
  warnings over 70 such pairs, none of them a mistake. A card whose screens are all further than a
  slip from the contract's is passed over, its `control` too, and so is a `ui`
  interface without a `screen`. The price: a screen renamed whole on one side — `SessionPanel` to
  `SessionView` — is not reported, and a short name two letters from another, `Tab` beside `Map`,
  warns though neither is a slip.
- **The other direction** — a card naming a screen whose contract calls it from no control — is not
  reported. On the pilot that card was right: a picture loads by itself, and a list is read when
  the page opens.
- **A name the prose gives another screen** counts too. `control` is read as prose, and the
  contract's control is found wherever it stands as a word of its own — also where the text says
  the control is the same as on another screen (`finish — as on SessionList, finish`). With such a
  mention a misspelling in the other place passes; the pilot's catalogue has a card written so. A
  stricter reading, the name at the start only, does not fit the cards measured: some open with
  what the control does and name it later.
- **A family** (`control_pattern`) has no one name for a card to write, and is not compared.
- **`where`** is not compared (§5.7).

**What pressing a control sent** (round 33). `calls` says what a control runs, and until round 33 it
was compared with the cards only — that each operation is described, where the first departs from,
that its card names the screen — never with the code. A pilot's frontend role reordered the chain
behind its «start» button on purpose, `[start, publish]` for `[replace, publish, start]`, and read
no finding: the inventory recorded which controls a state renders, not what pressing one sends. The
inventory may now carry `calls` in a state: for each control the producer pressed there, the
operations the press sent, in the order they went out, reads included. They are recorded through
the producer's own mocks of the API client — measured by running the screen, as the rest of the
inventory is, never read from source.

```json
{ "state": "draft", "fields": ["draft-name"], "controls": ["start-now"],
  "calls": { "start-now": ["demo.draft.seal", "demo.draft.publish", "demo.draft.list", "demo.pass.start"] } }
```

Check 5 compares what each state recorded for a control named as one anchor whose contract states
`calls` — an id, a chain or `null`:

- **A read the contract does not name is left out** of what was sent. A read is an operation whose
  card has no `data_transition` (null or absent) and no `mutates` (§5.8): a list reread after a
  write is not part of the chain, and an audit entry (`records_only`) does not make a reread a
  write. A read the contract names stays, so a chain of reads is compared too.
- **What remains equals `calls`** — the same operations in the same order, strictly: a step that
  runs only sometimes is pressed in the state where it runs. Otherwise `form_calls_mismatch`, which
  names both lists. `calls: null` with a write sent is the same finding.
- **An operation sent that no card describes** cannot be told a read from a write. It is
  `form_recorded_call_undescribed` and is left out of the comparison.
- `calls` that is not a map of control → list of ids is `form_inventory_malformed`, an error about
  the new key only; what is malformed is not compared.

Both findings are warnings: a new check over a field 1.x already had (§8). A repository that has
decided a control must send what its contract says writes `calls_mismatch: error` in its config
(round 34), as `uncontracted_screens: error` above: `form_calls_mismatch` is then an error, and the
run fails on it. `form_recorded_call_undescribed` stays a warning — it is about a card that is
missing, not about the control. The summary prints `calls: compared for N of M control(s) whose
contract states calls (n of K that name an operation)` — M counts those contract lines on rendered
screens, N the ones recorded in at least one state — so a control the inventory never pressed is a
visible silence, not a pass. `calls: null` is a claim too, compared like any other, so it stays in
M; K counts the lines whose `calls` names an operation and n those of them compared (round 34), so
that "4 of 265" does not read as 261 buttons that send a request and were never pressed. Without
cards — no `cards:`, or a glob that matched
nothing — a read cannot be told from a write: nothing is compared, and the line says NOT COMPARED.
An inventory without `calls`, as every inventory before round 33, is compared as it was under 1.8.
What is left out is left out on purpose:

- **A control the inventory does not press** is not compared; the summary line counts it. A
  contract line without `calls` makes no claim, and is not compared or counted.
- **A family** (`control_pattern`) has no one name to press, and is not compared.
- **A path of refusal.** A producer presses with mocks that succeed; a chain cut short by a refusal
  at its second step is not compared.
- **Who is signed in.** A chain that runs in full only for a signed-in user — a guest's «start»
  that keeps the draft on the device and starts nothing — is recorded where it runs in full. The
  guest's shorter chain is a screen state of its own, when the owner wants it held; the inventory
  carries no separate mark for it.
- **The reach of the mocks.** A producer that maps client functions to operations sees the calls
  that pass through its mocks: a client function that calls another past the mock drops an
  operation from the recording without a sign.
- **Reads when a screen opens**, rather than when a control is pressed, are not compared.
- **The other direction** — a card's `ui` interface describing a screen as it no longer works — is
  not covered; round 31 compares names only.

**Families.** Some screens render one element per item of a list that arrives at runtime — one
tab per project kind, the set of kinds owned by another service (issue #10). Listing them
literally makes the contract a second copy of that list, stale the day a kind is added; saying
nothing earns one `undescribed_element` per tab for elements that are entirely intended. A
`field_pattern` (or `control_pattern`) states the rule instead: `*` matches any run of
characters, everything else is literal. Every rendered anchor matching the pattern is accounted
for; `at_least` (default 1) is the floor per state — a screen that renders *no* tabs because the
backend returned nothing is a real failure, and before the floor nothing noticed it; `0` says the
family may honestly be empty. A family may be seated in a group verbatim; then every rendered
member must sit there. One line names one anchor or one family, never both; a pattern with no
`*` is refused — a literal wearing the wrong key would silently match one anchor while reading
as "the set lives elsewhere". Patterns are meant to stay rare and conspicuous, which is why the
literal key is not glob-capable: making every line a matcher would quietly turn contracts into
matchers.

```yaml
presents:
  - field_pattern: "kind-tab-*"
    shows: one tab per project kind returned by /bff/project-kinds, with the card count
    when: [live, kind_empty]
    at_least: 1
```

A line whose floor is `0` requires nothing, in a state the inventory never rendered as in any other.
Until round 37 it was told there that the family "is required", an error: 20 of the 73 findings of a
desktop application's first run. Such a state is still named, as a warning — a state misspelt reads
the same — and a line with a floor of one or more keeps the error.

**There only sometimes** (round 37). A refusal under a form, an «undo» after the first change: one
element, there in some moments of a state and not in others. The format had no word for it, and the
same application wrote 51 such elements as families — `save-error*` for `save-error`. The star costs
twice: a name misspelt still matches something or nothing, both honest for a family that may be
empty, and a family's `calls` are compared with nothing. A single anchor may carry `at_least: 0`
when the line says in words when it is there — `when_rule` for an element, `shown_when_rule` for a
control:

```yaml
presents:
  - field: save-error
    at_least: 0
    when_rule: after a save the server refused, until the next key press
    shows: why the record was not saved
    when: [editing]
controls:
  - control: undo
    at_least: 0
    shown_when: [editing]
    shown_when_rule: after the first change
    calls: demo.record.undo
```

Its absence is then no finding, its states still bound it — outside them it is
`field_out_of_state` or `control_out_of_state` — and a control's `calls` are compared like any
other's. An anchor that no state rendered at all is `optional_never_rendered`, a warning. The
checker does not read the rule; it refuses a line without one, or `at_least: 0` would be the cheapest
way to silence a missing element. `shown_when_rule` without `at_least: 0` relaxes nothing, as before.

**What was never rendered, counted apart** (round 37). An inventory older than the contracts, or one
that covers half the states, mixes two kinds of finding: a state nobody rendered, which is work for
whoever produces the inventory, and a state that was rendered otherwise, which is about the screen.
In one such run 322 of 345 errors were of the first kind. When there is any, check 5 prints a line
of its own: `unrendered: N finding(s) name a state or a screen the inventory never rendered, where
nothing was compared; M differ from what it rendered`.

**Screen states versus data states.** `shown_when` names states of the *screen*; a card's
`data_transition.from` names a state of the *data*. When a screen has more states than the data
does, the two cannot agree without one of them lying (issue #11): a create form has `absent`, then
`links_blocked` — a malformed URL typed, the submit greyed out with its reason printed beside it,
which exists as its own screen state because that is the only way to *prove* the reason is shown
— and both are `absent` for the data. A `states:` map declares the relation once, at the top;
the shown_when rule compares **through** it; an unmapped screen state maps to itself, so a
contract without the map behaves exactly as before. The map cuts both ways: a control offered in
a post-write screen state (`not_arrived`, mapped to `live`) that calls an operation departing from
`absent` is a conflict — pressing it there creates a second record, the real defect the map first
made visible.

```yaml
states:
  absent:        { data: absent }
  links_blocked: { data: absent, note: a malformed URL typed; the submit is greyed out with its reason }
  not_arrived:   { data: live,   note: "the create succeeded, some typed fields did not land" }
```

What the format still cannot say, stated rather than discovered: *shown but disabled*. The
inventory records presence, not enabled-ness; a `disabled_when` would need the producer
convention to grow a second attribute, and that is a round of its own with a measured case first.

**Validating the contract itself.** Form contracts pass through `validate` like cards do, told
apart by the `usedesign_form: 1` marker. Measured on 0.5.0, which had no such validation: a
contract with `presents` misspelled as `presnts` lost its whole "must show" section silently,
and every line of it resurfaced as somebody else's `undescribed_element` warning — the typo did
not fail, it changed whose problem it looked like. The rules are hand-rolled with named codes,
in both implementations, so the two agree on *what* is wrong.

When a run holds cards as well as contracts, `validate` also reads every `calls` entry against
the cards of that run (round 29): an operation no card in the set describes is
`form_calls_undescribed`, a warning, with its place in the chain. Since round 31 each card it
finds is read against the screen and the control that call it, as check 5 reads it —
`form_screen_not_in_card`, `form_control_not_in_card`. A run of contracts alone has nothing to
compare against and stays silent on both; `check` with `cards:` is where the full comparison lives.

| Finding | Means |
|---|---|
| `unknown_field` | a key the format does not know — the typo named as itself |
| `missing_required_field` | `usedesign_form` / `id` / `screen` / `presents`, or a required key inside a line |
| `malformed_form_id` | the id is not `<area>.<object>.<name>` |
| `duplicate_element` / `duplicate_control` / `duplicate_group` | one anchor, two lines — the inventory can prove it only once |
| `removed_also_required` | one document both requires and forbids a control — self-contradiction, not a TODO |
| `unknown_group_member` | a group names a member the contract never declares |
| `element_in_two_groups` | an element renders in one place; two claims cannot both hold |
| `invalid_enum_value` | a group `role` or a contract `maturity` outside the vocabulary |
| `literal_and_pattern` | one line names both an anchor and a family — two claims the inventory cannot tell apart |
| `pattern_without_wildcard` | a family with no `*` — a literal wearing the wrong key |
| `malformed_at_least` | the floor is not a non-negative integer; or a single anchor carries one other than `0`, or a `0` without the words that say when it is there (round 37) |
| `malformed_when_rule` | `when_rule` is empty or not text, or stands on a single anchor without `at_least: 0` (round 37) |
| `malformed_states` | `states` is not a map of screen state → `{ data }` |
| `malformed_calls` | `calls` is not an id, a list of two or more ids in call order, or null — a list of one is a string wearing brackets (round 27); or, as a map by state, it names other states than `shown_when`, fewer than two, or a value that is none of the three (round 37) |
| `undescribed_form` (warning) | `opens` points at a contract outside the validated set — honest incompleteness, the counterpart of `undescribed_counterpart` |
| `form_calls_undescribed` (warning) | validated together with cards, a `calls` entry names an operation no card in the set describes (round 29) |
| `form_screen_not_in_card` / `form_control_not_in_card` (warning) | validated together with cards, a card that describes screens misspells the screen of a contract calling it, or misses the control (round 31; tools 1.7.1) |

### 7.6 Scoping the checks per repository

`checks: [5]` in the config limits which checks run: a config with `checks:` runs exactly the
checks it names. Without the key, checks 1–4 run, and check 5 runs when the config declares
`forms:` (§7.5), and check 6 when it declares `no_screen:` (§7.7). A frontend repository serves no
routes and owns no tables; running checks 1–4 there would fail on inputs that cannot exist, and a
check that always fails gets ignored — the report-mode lesson one level up. Scoping is declared in the
config, visible in review; **within the declared scope, "cannot run" still means "not passed"**.

The config's keys are enforced at load, not merely published in `config.schema.json`: a
misspelled `cheks:` used to be accepted silently — the scoping vanished and the check it was
meant to skip failed pointing at a different cause (issue #4). Both implementations refuse an
unknown key, naming it and the known set. A value of another type than the schema gives its key —
`cards: 5`, an `exclude` rule that is not a map, `evidence_horizon_days: "30"` — is refused the same
way (tools 1.5.1), naming the key and the type it needs; `null` is an absent key. So is `checks: []`
and a number outside 1–6 there: it ran no check and passed. So are the two keys that set how strict
a finding is, `uncontracted_screens` and `calls_mismatch`, holding a word other than `warning` or
`error` (tools 1.10.0): read by type alone, `Error` passed and meant `warning`, and the stricter
setting a repository wrote was dropped without a word. The config is read as YAML 1.2, a key
written twice refused, as §6 reads front matter. A path in the config is read from the config's
directory, and an absolute path is that path (tools 1.6.0: the 1.5 reference joined it under the
directory). `code_root` is a directory: a file there is `code_root_missing`, as a path that does
not exist is. A `maturity_evidence.implemented` path is in the repository, read under `code_root`
— `/src/x.ts` too.

A frontend repository may still list `cards:` — pointing at a sibling checkout of the server
repository, which a gate performs only when it holds a read token (the starter kit shows the
step). When that checkout did not happen the glob matches nothing, and every `calls:` in every
contract turns into `form_calls_undescribed` — a fact about the checkout wearing the words of a
fact about the cards. Check 5 therefore says `no_cards_found` once, as a warning, before those
consequences, and only when `cards:` was declared: a config without the key has nothing to
find and earns no warning.

### 7.7 Check 6 — a screen or a reason

A card that describes no screen is held to nothing on the screen's side (§7.5), and two facts hide
behind that silence: its author has not reached the screen yet, or no person will ever press it. A
pilot kept the list of operations nobody can reach by a script of its own; of its 114 cards 65
described a screen, 34 were called for a user by another service, and 15 said nothing (round 37). The
config says why, by rule, as `exclude` says why a route is no operation:

```yaml
no_screen:
  - operation: "*.on-behalf"
    reason: Called by another service for the user; no person presses it.
  - operation: demo.record.expire
    reason: Runs by the night schedule.
```

`operation` is an id, or a pattern over ids read as a `cards:` file name is; `reason` is text and
never empty, and a rule without one stops the run as any malformed config does. The check runs when
`no_screen:` is written, even as `[]`, or when `checks:` names 6.

| Finding | Means |
|---|---|
| `operation_without_screen` (warning) | the card has no interface with `transport: ui`, and no rule says why |
| `dead_no_screen` (warning) | the rule explains no operation without a screen: the card describes one now, or the pattern is wrong |

The summary says how many cards describe a screen, how many have none for a stated reason, and how
many have neither. Neither finding is an error: an operation without a screen is a question for a
person, not a contradiction in a card. A rule stands in the config and not in the card, so that one
line answers for every twin of a kind.

### 7.8 How an inventory is read (round 39)

The three inventories — routes, storage, forms — are JSON, each with a published schema
([routes](schema/route-inventory.schema.json), [storage](schema/storage-inventory.schema.json),
[forms](schema/form-inventory.schema.json)). `check` holds a file to its schema **before** it compares
the file with anything:

| What is wrong | What is reported | Is the file compared |
|---|---|---|
| No marker (`usedesign_inventory: 1` and its two siblings), no `produced_by`, an empty list of routes or stores, a method outside the list, `calls` written wrongly | the finding of its own that each had before this round | yes |
| Anything else the schema refuses | `inventory_malformed`, `storage_inventory_malformed` or `form_inventory_malformed`: the place and the words of the schema, `/routes/3/path must match pattern "^/"`, a line for each | no |
| The text is not JSON | the same code, `not valid JSON` | no |
| No such file, or nobody can open it | `inventory_missing`, `storage_inventory_missing` or `form_inventory_missing` | no |

A file that is refused is refused whole. Compared in part it would report what follows from its own
mistake: a route without its slash was wild and phantom at once, and a key written as text instead of
a list was compared letter by letter.

These are errors from their first day, although a new check over existing fields arrives as a warning
(§8): the schemas have refused such files since they were published, and only the checker let them
through. It is a minor version all the same, because a run that passed can fail. What 1.14 let
through is in what no check compares — `source`, `produced_by`, `produced_at`, `environment`, the keys
of an index, a `within` that is null. **A key with nothing to say is left out, not written as null.**

## 8. Maturity of this specification

v0.2 was reached by writing cards for eight real operations of a production system and recording
where the format broke:

| Round | Areas exercised | Fields the format was missing |
|---|---|---|
| 1 | CRUD, async ingestion, curation UI, read-only helper | `async_execution`, `concurrency`, `serves_step` |
| 2 | RPC protocol, security administration, cross-system boundary | `transport`, `quota`, `reversibility`, `sensitivity`, `consumer_boundary`, `contract_version` |
| 3–5 | Building the three checks — *using* cards instead of writing more of them | None |
| 6 | A second implementation, written from this document and the schema | None |
| 7 | Natural-language question answering, undo of a lifecycle change, paged search, attachments | **Four, listed below. `steps[]` is affected, so v1.0 is not reached** |
| 8 | Repairing round 7 — the four gaps closed, cards rewritten against the repairs | **Five**, all optional: `outcomes[]`, `continuation`, `parameters[]`, `to` as a set, `not_applicable` |
| 9 | **A different system entirely** — first round on a repository the format had never seen | Three optional fields, one normalisation bug, one rule fitted to its own example |
| 10 | **A screen against a described operation** — one real button traced from control to pixel | One, optional: `covers_outcomes{}` (§5.7) |
| 11 | **Four more screens** — a form, a service operation, and a bulk pair | None new. Round 10's own rule corrected twice: job states out of the vocabulary, per-item failures in; plus `outcomes_indistinguishable` |
| 12 | **The layer below** — cards against a live schemaless store | One, optional: `data.storage[]`, plus check 4 (§7.4) |
| 13 | **The layer above, inverted** — the owner authors form contracts first; the rendered screens answer | Two optional artifact kinds: the form contract and the form inventory, plus check 5 (§7.5) |
| 14 | **The contract's own shape** — a planted `presnts` typo passed 0.5.0 silently; plus grouping by purpose (headers, footers, tables) | One optional field: `groups[]`; validation of form contracts with named codes (§7.5) |
| 15 | **The seating chart against the measurement** — the producer records each anchor's container chain; membership becomes checkable and immediately refutes its own author's contract | One optional inventory key: `within`; findings `member_out_of_group`, `group_missing` (§7.5) |
| 16 | **Foreign ground files its findings** — five issues from the first outside pilot, measured on a live service | `records_only` on provenance (§5.8), `entities: []` (§5.8), `route_not_yet_served` (§7.1), config keys enforced at load (§7.6), the starter kit names its inventory's blind spot |
| 17 | **The pilot's second round** — four issues from check 5 on foreign screens: a contract written ahead of its screen is red by construction; a family of elements named from runtime data cannot be stated; screen states outnumber data states; and a colon in a test name made a proven card read as unproven | `maturity` on the form contract with `form_not_yet_built` / `form_maturity_stale` (§7.5), `field_pattern` / `control_pattern` / `at_least` (§7.5), the `states:` map (§7.5), exact-before-heuristic test-id matching (§7) — all optional |
| 18 | **Two lies the vocabulary forced** — writing the lifecycle cards of a live service: an operation departing from any of three states could only say `from: any` (which switches the shown_when rule off), and a surface that honours a revision without requiring it had to claim either `etag_required` or `none_by_design` | `data_transition.from` as a set (§5.2, §7.5); `etag_optional` (§5.4); the starter kit shows a frontend gate how to see a sibling repository's cards — all optional |
| 19 | **The frontend gate without its sibling** — the first run with `cards:` declared but the server checkout absent: every `calls:` read as undescribed, a fact about the checkout in the words of a fact about the cards | None. Check 5 names the cause once: `no_cards_found` as a warning, only when `cards:` was declared (§7.6) |
| 20 | **A number in prose** — `tested: 5 tests` kept by hand while `tests[]` grew, three times in one day | None. `tested_count_mismatch`, a warning, only when the prose opens with a digit (§5.2) |
| 21 | **Four cards of the workout screen** — a read with two endings, a create with a race window, and two writes that change fields but not the state | None. `reversibility_overstated` now respects `mutates`: a null transition with named fields is a write, not a read |
| 22 | **A tombstone on foreign ground** — the pilot's backend role wrote its first card unaided: a soft delete with no precondition where its neighbours require one; the card demanded three tests | None. Three questions recorded, not fields: `none_by_design` asserts an intent where only an absence was measured; `to: deleted` names a tombstone as a state; `tested: N` restates what `tests[]` already counts |
| 23 | **Four reads and a create on the athlete's path** — two reads with a single ending could name every refusal and not the success; one create is called from three places, one of them without a human | One, optional: the reserved key `ok` in `covers_outcomes{}` (§5.7), with `default_success_uncovered` (warning) and `ok_reserved` (error). And a repair to this document, not the format: the interfaces map was always open — one `ui-<caller>` entry per calling screen — but §5.7 showed three fixed keys, and two rounds read it as one screen per operation |
| 24 | **Round 22's first question, answered** — a soft delete with no precondition and no reason in the code could only claim `none_by_design`, an intent nobody measured | One, optional: `concurrency.mode: none_unexplained` (§5.4), always warning `concurrency_unexplained` so the gate carries the debt instead of the prose |
| 25 | **Three families described whole, from both ends** — the workout pass (8 cards, three with no calling screen), plans (6) and catalogs (7); the gaps of the first ten cards closed by 29 tests | None. Fourteen candidates recorded, all inside 1.x — among them an operation that exists twice over one handler, an element rendered outside its states, a screen no contract describes, and a gap no test can close |
| 26 | **Four of round 25's candidates, the first round under the §8 promise** — twins that run one handler and could only repeat each other's steps; a leak the elements had and the groups did not; a screen that renders with nothing describing it; three different reasons read as one "no test" | Two optional fields: `variant_of` (§5.2e) and `coverage_gaps[].kind` (§5.9); one optional config key, `uncontracted_screens`; two warnings over fields 1.0 already had, `field_out_of_state` and `form_uncontracted_screen` (§7.5). Every new error is about a new field |
| 27 | **A chain behind one button** — a pilot's frontend role describing a draft's footer: "save as plan" renames the draft, then publishes it; "start" also starts a pass. One operation per control let the form contract name one step and the cards another, and neither could be checked against the other | One spelling of an optional field: `calls:` as a list in call order (§7.5) — the shown_when rule reads the first operation, and every operation of the chain must be described. The one new error, `malformed_calls`, is about the new spelling only |
| 28 | **Context hid the collapse; a line number was demanded where §5.7 advised against one** — a pilot catalogue re-measured its screens and wrote where and why into every refusal: each value became unique, and refusals sharing one status line stopped being reported. Most of its step sources named files only — steps spread across a file, code that moves — and one line-numbered source it checked had drifted about 110 lines in silence; the schema refused the file-only ones (issue #12). On its 93 cards the new reading turns 33 `outcomes_indistinguishable` warnings into 47, none lost | None new. `outcomes_indistinguishable` compares the words inside «…» or “…” — case-folded and NFC-normalised, a mark part of the word before it, spans of two words of two letters or more, as a set — and falls back to the whole value; computed from the 1.2 key, it still reports every pair 1.2 reported (§5.7). `steps[].source` accepts a path alone and `path#Symbol` besides `path:line` — what §5.7 already recommended; a widening, not a break: every card with zero errors under 1.2 still has none. No new code |
| 29 | **Protection the caller never sees, and a contract read only after its screen** — a pilot's request queue guards five writes with a conditional write on a revision the server keeps to itself, and the vocabulary offered only `none_by_design`, a label that said the opposite of the code; a contract written ahead of its screen had its `calls` read by nothing until the screen rendered (issue #13); `validate` pointed at a config, an empty directory or plain Markdown printed `0 error(s)` over nothing, and a card with a line above its front matter dropped out of the count in silence (issue #14) | One value of an existing field: `concurrency.mode: server_read_version` (§5.4) — a widening, as in round 28: every card 1.3 read with zero errors still has none. Check 5 reads the `calls` of a `designed` contract before its screen renders, `form_calls_undescribed` and `shown_when_conflicts_transition` there as warnings (§7.5); `validate` reads `calls` against the cards of the same run, a warning (§7.5). A path with nothing to validate is refused with exit 2, and a collected file whose front matter cannot be read is counted as `missing_required_field` — it carries none of the frozen required keys, so 1.3 skipping it unread was a validator accepting what this document already forbade, fixed (§6). No new code |
| 30 | **The line among the quotes** — a pilot catalogue's refusals told a whole screen story each, what flickers, what is reread, which footer comes back, with the one line that differs quoted among buttons and statuses; and a refusal the screen cannot reach said "the same banner as unauthorized" in prose, which nothing compares | One spelling of an optional field: a `covers_outcomes` value may be a pair `{shows, where, note}`, or a list of two or more pairs (§5.7); `outcomes_indistinguishable` compares the lines of `shows`, with no floor, beside the quoted spans of text values, and never `where`. On its cards, 220 refusals rewritten as pairs turn 129 outcomes in groups into 161, no group lost. The one new error, `malformed_outcome_pair`, is about the new spelling only |
| 31 | **The card names the screen that calls it** — a pilot's backend author broke one card on purpose — its screen by a letter, and a control's name — to prove a check they were about to rely on, ran `validate` over the cards together with the frontend's contracts and read no finding: nothing compared a card's `screen` and `control` with the contract calling it. On the pilot's catalogue 11 of the 12 links from a contract's control to a card held as written; the twelfth was a card not yet brought to its screen, and its author brought it there the same day | No new field. Two warnings over fields 1.0 already had, `form_screen_not_in_card` and `form_control_not_in_card` (§7.5): a card that describes screens names the screen of every contract whose control calls it, and the control as a word of its own. A card that describes no screen is not held to it, so the pilot's catalogue and this repository's corpus pass as they did. No new error. Tools 1.7.1 kept the screen half to slips — another letter case, two letters off or fewer — once a second product, naming its screens one way in cards and another in contracts, drew 113 warnings from 1.7.0, none a mistake |
| 32 | **A step where the call ends early** — a pilot's 24 writes on behalf of a user replay a stored answer by `Idempotency-Key`: the target and the consent are checked again, and the precondition, the domain steps and the commit do not run; the audit line is written only when the re-check refuses. The cards said it in prose; one of them listed its If-Match check before the replay for seven weeks, with a passing test on every step. The key binds neither the body nor the headers, and nothing in the format could say so | One, optional: `short_circuit { when, returns, runs_again, binds, unbound, on_unbound }` on a step (§5.3) — the later steps it does not name in `runs_again` do not run on the short path. Three errors on the new field, `short_circuit_unknown_step`, `short_circuit_step_not_after` and `short_circuit_malformed`, and one warning, `guard_bypassable`: a request part the short path does not bind, with nothing said about what a call that differs there receives. A card without the field validates as it did under 1.7 |
| 33 | **What a button sends against what its contract says** — a pilot's frontend role reordered the chain behind its «start» button on purpose and read no finding: `calls` was compared with the cards, never with the code, and the inventory recorded which controls a state renders, not what pressing one sends | One optional inventory key: `calls` in a state — control → the operations pressing it sent, in order (§7.5). Check 5 leaves out the reads a contract does not name and compares the rest with its `calls`, strictly; `calls: null` with a write sent is the same finding. Two warnings, `form_calls_mismatch` and `form_recorded_call_undescribed`: a new check over a field 1.x already had. A summary line counts the controls compared out of those whose contract states `calls`, and says NOT COMPARED without cards. The one new error, `form_inventory_malformed` on a malformed `calls`, is about the new key only; an inventory without it is compared as under 1.8 |
| 34 | **A finding a repository can make fail, and a count that reads right** — a pilot's frontend took round 33 into its gate and named two things: a reordered chain was a warning and `check` exited 0, so a gate that fails on the exit code passes it; and "compared for 4 of 265" read as 261 unpressed buttons that send a request, while M counts `calls: null` too. Checking the precedent for the first, `uncontracted_screens: Error` turned out to pass and mean `warning` | One optional config key, `calls_mismatch`, `warning` by default: `error` makes `form_calls_mismatch` an error, as `uncontracted_screens: error` does for its finding; `form_recorded_call_undescribed` stays a warning. The summary line keeps N and M and adds how many of the controls whose `calls` names an operation were compared. Both keys that set how strict a finding is refuse a word other than `warning` or `error` at load — a validator that accepted what the schema already forbade, a fix and not a rule change |
| 35 | **What a screen cannot reach, and what it shows alike on purpose** — after round 30 a pilot's backend author asked why its catalogue reported 53 groups of outcomes when the cards' prose called 69 of the 180 outcomes in them unreachable from their screen; 12 of the groups had at most one reachable outcome left. The same author asked for a way to say that a group is shown alike on purpose | Two optional spellings (§5.7): a `covers_outcomes` pair may hold `unreachable` — the reason — and keep `shows` and `where` for the reader, compared with nothing; `same_line` on an interface names whole groups shown alike on purpose, each with a reason, and accepts a group only when it names exactly its outcomes. One new error, `malformed_same_line`, about the new field only; one warning, `same_line_unmatched`, for an entry that no group matches any more. An `unreachable` that is empty, has a key besides `shows`, `where` and `note`, or stands on one line of a list is `malformed_outcome_pair`. `validate` counts both on a line of its own when either is declared; a card without them validates as under 1.10 |
| 36 | **What a screen keeps silent about on purpose** — the catalogue of round 35 still wrote 23 outcomes as null, in 9 cards: 10 said in prose why the screen stays silent, 3 of them waiting for a decision nobody had made, and 13 gave no reason the round could check — a reason in prose beside a warning that cannot carry it | One optional spelling (§5.7): a `covers_outcomes` pair may hold `silent` — the reason the screen shows nothing — and beside it only `note`; such an outcome is not `outcome_unshown` and is compared with nothing, and null stays the silence nobody has decided, with its warning. No new code: a `silent` that is empty, has a key besides `note` — `unreachable` among them — or stands on one line of a list is `malformed_outcome_pair`, and a `same_line` entry naming it is `malformed_same_line`. `validate` adds the count to its declared line when a run keeps an outcome silent; a card without `silent` validates as under 1.11 |
| 37 | **A window without HTTP, and what is there only sometimes** — another product described a desktop application, 24 cards and 9 windows, and a pilot asked about the operations no button calls. The application wrote 51 of its 57 families as a star for one element that is not always there; its «save» calls different operations in different states; one outcome leaves the status line as it was before the press; a line that requires nothing was an error in 20 of 73 findings; 97 untested steps hid the 11 findings about words | Seven additions, all optional: `at_least: 0` on a single anchor with the words that say when, `when_rule` for an element (§7.5); `calls` as a map by state (§7.5); `before` on an interface and `outcome_unchanged` (§5.7); the transport `ipc` with `command`, compared by check 1 (§5.7, §7); check 6 with the config key `no_screen` (§7.7); a line that counts what was never rendered apart (§7.5); one `step_unproven` for a card (§7). New errors are about the new spellings only: `malformed_when_rule`, `malformed_before`, `incomplete_ipc_interface`. New warnings: `optional_never_rendered`, `outcome_unchanged`, `operation_without_screen`, `dead_no_screen`. `form_state_missing` on a line with `at_least: 0` is a warning now. Cards, contracts and configs without the new keys get no new finding |
| 38 | **A value a comment cut short** — on a pilot's two repositories 20 unquoted values in 9 files ended at ` #` and a ticket number: 14 in three form contracts, 6 in six cards; the cards of a second product had 6 more. A note that explained a state read "card", and `validate` had passed every one of them for weeks: the rules read values, and the half of the sentence was gone before any rule began | No new field. One warning, `value_cut_by_comment` (§6), over the text of the front matter, on cards and on form contracts: the field, the line and the number the value was cut at. No new error; a value in quotes or in a block, and a comment written `# word`, get no finding |
| 39 | **An inventory nobody held to its schema** — a script that spoils one field at a time asked both implementations about 952 spoiled inventories. 201 ended the reference with an error of its runtime, about 519 the two did not give the same answer, and 135 passed without a word though the schema refuses them. `source` was a number, a key was text instead of a list, a dump had stopped halfway | No new field. `check` holds an inventory to its schema before it compares it (§7.8): what the schema refuses is `inventory_malformed`, `storage_inventory_malformed` or `form_inventory_malformed`, three codes that existed, and such a file is compared with nothing. An inventory the schema accepts gets the findings it got under 1.14 |

**Criterion for v1.0:** not "no more breakage" — untouched areas will always break something —
but *a round that changes only optional fields, never required ones*. Rounds 9, 10 and 11 all
meet it; three consecutive qualifying rounds on foreign ground is when the claim starts to mean
something.

**v1.0 — declared 2026-09-13.** The criterion held from round 8 to round 24: seventeen consecutive
rounds, on three stacks, in which no required field changed. From here the number promises:

- **The required keys of a card are frozen** — `id`, `title`, `actors`, `maturity`, `steps`,
  `concurrency`, `interfaces`, `data`, `provenance`, `reversibility`, and one of `scenario` /
  `serves_step`. A card with zero errors under 1.0 has zero errors under every 1.x. The same
  freeze covers the form contract, the inventories and the config file. The promise is about
  the keys a version defines: the top level of a card is open, and a key written there before
  any version defined it is read once a round does — a card that carried a `variant_of` of its
  own before round 26 is checked under 1.1 (on the pilot's two repositories none did, measured
  2026-09-14).
- **A round may add** optional fields, optional artifact kinds and new diagnostic codes. A new
  check over fields that already exist arrives as a warning, never as an error.
- **Renaming or removing a field**, changing what a required field accepts, or promoting a warning
  to an error is 2.0. Fixing a validator that accepted what this document already forbade is a
  patch, not a rule change.
- **The package follows the format:** 1.x.0 adds, 1.x.y fixes, 2.0.0 breaks.

The rounds continue; the table above keeps growing. What changed on this date is only what a
round is allowed to do to a card that already exists.

**v1.6 — how the text is read, no round (2026-10-18).** Not a measurement on foreign ground but
the record of two readings of the implementations side by side: they read the same text apart — a
tab after a colon, a raw U+2028, a file of CR line ends, a value that ends in U+FEFF — so one card
passed one checker and failed the other. §6 now says how the text is read, and both read it with
one parser. Four things YAML can write and 1.5 read are refused there — a collection as a key, an
alias inside its own node, half of a surrogate pair, nesting past 64 levels — and none of them is
a value this document describes; a card that 1.5 passed with one of them, in a key no rule reads,
has an error under 1.6.

⚠️ Round 11 is the first round whose findings were mostly about **the previous round's rule**
rather than the format. A rule written from one measurement fits that measurement: `covers_outcomes`
was built from a button that ends immediately, and it failed the first card whose operation keeps
living afterwards. Worth stating plainly, because it is the same failure as axis F in round 9 —
the second occurrence of a pattern, not a one-off.

### 8.0 What a different system found

Rounds 1–8 all ran against one system. Round 9 pointed the tool at an unrelated codebase, and the
first defect surfaced **before a single card was written**:

- **The checker was silently wrong, not merely limited.** That API writes actions the AIP-136 way,
  `POST /progress/{id}:finish`, and path normalisation read the suffix as a parameter. Eight of its
  routes collapsed into two shapes; declare one and the checker calls all of them declared, then
  reports a clean run. See `design/route-conformance.md` §4a.
- **A rule written from one example was fitted to that example.** Axis F required
  `continuation.after` to name an outcome, because the single case in hand suspended on one. A
  request thread suspends on a *job state* and waits there for a person — the axis held, its check
  did not.
- **Two assumptions failed together**: one call, one record, one ending. A bulk endpoint reports
  per-item failures inside a success, and one route carries several operations chosen by a request
  field. Both are ordinary REST; the format called the first unwritable and the second a defect.
  See `design/bulk-and-dispatch.md`.

And two things held that had been argued for rather than demonstrated: `data_transition.to` as a
set fitted an operation whose destination comes from *completeness* rather than history, and the
separation of axes E and F stopped being an argument the moment one record needed both.

None of this was findable on the original system. **A format tested on one codebase is partly a
description of that codebase**, and the only way to learn which part is to take it somewhere else.

### 8.0a What building a gate proved

Round 9 checked an unfamiliar system by hand. Wiring the same checks into that repository's CI
produced four findings that no amount of design could have supplied:

**Cards cannot live apart from the code.** The specification has always said so; CI made it a
fact. Both repositories were private, and a CI job's token reaches only its own repository —
cards kept elsewhere need a cross-repository secret, and a secret that exists for documentation
is the first thing removed when permissions are tightened. The check would then go quiet, which
is the failure mode this project exists to prevent.

**A tool that cannot be installed cannot be adopted.** With no published package, the gate clones
the tool and builds it from source on every run: three extra steps and a dependency on somebody
else's `main`. Publishing stops being roadmap decoration and becomes a precondition.

**The report format is a real barrier.** .NET emits TRX, not JUnit. A one-line package
(`JunitXml.TestLogger`) closes it — but it is a change to the checked repository, and every
ecosystem will have its own version of that line.

**A gate on a partly-described system must not fail the build.** 108 of 113 routes were described
by nobody. A strict gate would fail every build over honestly-acknowledged incompleteness, and be
switched off within a day — teaching people to hide incompleteness rather than declare it. Report
mode is the honest setting, with the cost that **report mode is what everybody ignores**; the
condition for switching to strict belongs in the file itself, so it cannot be quietly forgotten.

A fifth thing was confirmed rather than found: cards name tests in short form, the native JUnit
logger writes them fully qualified, and the matching rules held across a change of report
generator — until then they had only ever been tested against output the same author produced.

### 8.1 What round 7 broke, and what round 8 did about it

**All four gaps are closed, and a fifth was found while closing them.** The repairs are below;
the original failures are kept because a specification that hides what it once could not say
teaches people to trust it further than they should.

| Gap | Repair | Section |
|---|---|---|
| A terminal outcome that is neither success-as-usual nor a violation | `outcomes[]` — the `job_states` machinery, unlocked from axis E | §5.2a |
| An operation that stops and waits for a person | `continuation` — **axis F** | §5.2b |
| A target state taken from the record's history | `data_transition.to` may be a set, with `determined_by` | §5.2 |
| What an operation does to its own request | `interfaces.*.parameters[]` with `handling` | §5.7 |
| **Found while repairing:** no honest `reversibility` for a read | `not_applicable` added to the enum | §5.8 |

Four new checks came with them, and all four need nothing but the card itself:
`undeclared_response` · `continuation_without_outcome` · `decorative_parameter_not_in_path` ·
`reversibility_overstated`.

A fifth arrived in round 20, from the same family — a number in advisory prose is still a claim:
`maturity_evidence.tested` that opens with a digit is compared with the length of `tests[]`, and a
difference is `tested_count_mismatch`, a warning. Free text without a leading number is never
compared. The count had been kept in step by hand three times in one day on a live service before
the rule existed; hand-kept numbers rot exactly like a version pin in a README.

**What repairing cost the existing corpus: nothing.** No required field changed, and every card
written before round 7 still validates. By the v1.0 criterion this round qualifies — but it would
be self-serving to count a repair against a criterion about *breakage*. The honest reading:

> Round 7 broke the format in five places. The repairs are additive, which is the good news.
> Whether they are *right* is decided by the next round that has not seen them.

### 8.2 The original failures, as recorded

Round 7 wrote cards for four areas no earlier round had touched, and four things could not be
said honestly. They are listed here rather than quietly fixed, because a specification that hides
what it cannot express teaches people to write cards that lie.

**① A terminal outcome that is neither success-as-usual nor a violation.** A question-answering
operation returns *"the catalogue has nothing on this"* — with a success status, having done
everything it was asked. It is not a violated step: no rule was broken. It is not a notice: the
whole shape of the response changes. Writing it as `on_violation` with a success HTTP code lies
twice.

The machinery already exists: `async_execution` carries `job_states` and `terminal`. It is
**locked inside axis E**, available only when the response does not mean the work is done. What
is missing is the same idea for an operation that answers immediately.

**② An operation that stops and waits for a person.** The same operation can answer *"your
question is ambiguous, here are the candidates"*; the next call carries the chosen candidate and
continues where the first stopped. This is not axis E: an async job progresses on its own and
`observe_via` says where to watch it. Here nothing progresses. **A human decides, or nothing
happens.** No existing field expresses this, not even badly.

**③ A target state taken from history rather than from a rule.** An operation that undoes a
retirement returns the record to *the state it was in before* — which may be draft or published,
depending on that record's own past. `data_transition` requires `{from, to}` as two constant
strings. `to: draft` is false for half the records; `to: previous_state` names a variable where a
value belongs, and nothing can check it.

Undo operations as a class have this shape: **they return the system to where it was, not to
where the card says.**

**④ What an operation does to its own request.** Two variants, one gap:

- a paging parameter above the maximum is **silently clamped**, not rejected. The caller who
  asked for 5000 and received 100 will conclude the data ran out;
- a path parameter is **decorative** — the real value is derived from the caller's identity, and
  substituting anything else changes nothing.

Both must be written down, and there is nowhere to write them. `quota` is about call frequency,
not about substituting a parameter.

Three of them — ① and both halves of ④ — are one gap seen from three sides: **the format speaks
well about what an operation does to the data, and poorly about what it does to its own request
and its own response.** One decision closes all three, and it probably looks like `job_states`
generalised out of axis E.

Nothing here is scheduled. A specification that promises fixes on a date is making the claim
check 3 exists to refuse.

### A note on this document's own consistency

Before publishing, this specification was checked against its own schema and examples — the same
exercise it asks of everyone else. It failed in seven places: a field present in the schema and
in an example but described nowhere here; a rule stated in prose that the schema did not enforce;
one term spelled two ways across two files.

All seven are fixed. The point of recording it is not modesty. A specification is a description
like any other, and descriptions drift from what they describe — including this one, including
while its author is writing about drift. That is the argument for check number three.
