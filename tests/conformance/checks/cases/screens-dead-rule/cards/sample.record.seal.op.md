---
id: sample.record.seal
title: Seal a record
scenario: sample.flow
actors: [editor]
maturity: conceived
data_transition: { from: draft, to: sealed }
concurrency:
  mode: none_by_design
  rationale: One author, one record.
  source: docs/design.md:1
steps:
  - id: s1-commit
    text: Seal a record
interfaces:
  rest: { transport: http_rest, method: POST, path: "/records/seal" }
  ui: { transport: ui, screen: RecordCard, control: "button[data-action=seal]" }
data:
  entities: [record]
provenance: none
reversibility: irreversible
---
Seal a record.
