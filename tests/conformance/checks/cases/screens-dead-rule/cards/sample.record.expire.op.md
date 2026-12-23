---
id: sample.record.expire
title: Expire old records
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
    text: Expire old records
interfaces:
  rest: { transport: http_rest, method: POST, path: "/records/expire" }
data:
  entities: [record]
provenance: none
reversibility: irreversible
---
Expire old records.
