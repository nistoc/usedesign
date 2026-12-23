---
id: sample.record.close
title: Close a record
scenario: sample.flow
actors: [editor]
maturity: implemented
maturity_evidence:
  implemented: src/commands.rs
data_transition: null
mutates: [name]
concurrency:
  mode: none_by_design
  rationale: One window, one record.
  source: docs/design.md:1
steps:
  - id: s1-commit
    text: Close a record
interfaces:
  window:
    transport: ipc
    command: close_record
data:
  entities: [record]
provenance: none
reversibility: reversible
---
Close a record.
