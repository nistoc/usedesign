---
id: sample.record.rename
title: Rename a record
scenario: sample.flow
actors: [editor]
maturity: conceived
data_transition: #511 the record keeps its state
mutates: [record.name]
concurrency:
  mode: none_by_design
  rationale: See ticket #517; the last name written wins, and nobody edits a name at once
  source: docs/design.md:1
steps:
  - id: s1-found
    text: The record is there
    on_violation: { error: not_found, http: 404 }
  - id: s2-rename
    text: The name is written, since	#42 with its history
"exceptions: the rest": Names of closed records, #7 on the list, stay

interfaces:
  rest:
    transport: http_rest
    method: PATCH
    path: /records/{id}
    responses: [200, 404]

data:
  entities: [record]
provenance: none
reversibility: reversible
---

YAML reads ` #` as the start of a comment, so a plain value ends there: of the rationale the reader
gets "See ticket". `data_transition` lost all of its value and reads as null. The last cut stands
under a key the format does not know, and is named all the same.
