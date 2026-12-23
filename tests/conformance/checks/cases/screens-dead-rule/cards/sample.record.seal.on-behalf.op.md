---
id: sample.record.seal.on-behalf
title: Seal a record for its owner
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
    text: Seal a record for its owner
interfaces:
  rest: { transport: http_rest, method: POST, path: "/records/on-behalf" }
data:
  entities: [record]
provenance: none
reversibility: irreversible
---
Seal a record for its owner.
