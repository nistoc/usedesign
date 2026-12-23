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
  - id: s1-found
    text: The record exists
  - id: s2-draft
    text: It is a draft
  - id: s3-commit
    text: It is sealed
interfaces:
  rest: { transport: http_rest, method: POST, path: "/records/seal" }
data:
  entities: [record]
provenance: none
reversibility: irreversible
tests:
  - { id: SealTests.seals, covers: s3-commit, level: integration }
---
Seal a record.
