---
id: sample.record.add
title: Add a record
scenario: sample.flow
actors: [editor]
maturity: conceived
data_transition: { from: none, to: draft }
concurrency:
  mode: none_by_design
  rationale: One author, one record.
  source: docs/design.md:1
steps:
  - id: s1-commit
    text: Add a record
interfaces:
  rest: { transport: http_rest, method: POST, path: "/records/add" }
data:
  entities: [record]
provenance: none
reversibility: irreversible
---
Add a record.
