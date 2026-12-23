---
id: sample.record.revise
title: Revise a record
scenario: sample.flow
actors: [editor]
maturity: conceived
data_transition: { from: editing, to: revised }
concurrency:
  mode: none_by_design
  rationale: One author, one record.
  source: docs/design.md:1
steps:
  - id: s1-commit
    text: Revise a record
interfaces:
  rest: { transport: http_rest, method: POST, path: "/records/revise" }
data:
  entities: [record]
provenance: none
reversibility: irreversible
---
Revise a record.
