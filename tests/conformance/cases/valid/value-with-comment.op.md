---
id: sample.record.lock
title: "Lock a record #517"
scenario: 'sample.flow' #1 in the list of flows
actors: [editor]
maturity: conceived # 12 more to go
data_transition: { from: open, to: locked } #511 agreed
mutates: [record.state] #7
concurrency:
  mode: none_by_design
  rationale: >-
    Ticket #517: locking twice leaves the record locked.
  source: docs/design.md#12
steps:
  - id: s1-found
    text: The record is there
    on_violation: { error: not_found, http: 404 } #9
  - id: s2-lock
    text: |
      The record is locked #42
  # 3 more steps are planned

interfaces:
  rest:
    transport: http_rest
    method: POST
    path: /records/{id}:lock
    responses:
      - 200 #1
      - 404 #2

data:
  entities: [record]
provenance: none
reversibility: reversible
---

Nothing is lost here. A quoted value and a block keep their `#`; a number, a list and a map end where
they end; `#12` with no space before it is part of the value; and `# 12 more` is a comment, written
as comments are.
