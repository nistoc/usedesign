---
id: sample.record.publish
title: Publish a record
scenario: sample.flow
actors: [editor]
maturity: conceived
data_transition: { from: revised, to: published }
concurrency:
  mode: none_by_design
  rationale: One author, one record.
  source: docs/design.md:1
steps:
  - id: s1-commit
    text: Publish a record
interfaces:
  rest: { transport: http_rest, method: POST, path: "/records/publish" }
data:
  entities: [record]
provenance: none
reversibility: irreversible
---
Publish a record.
