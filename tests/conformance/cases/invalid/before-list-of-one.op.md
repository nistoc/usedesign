---
id: sample.task.hand
title: Hand a task to its reader
scenario: sample.flow
actors: [editor]
maturity: conceived
data_transition: { from: ready, to: handed }
concurrency:
  mode: none_by_design
  rationale: Handing a task twice leaves it handed.
  source: docs/design.md:1
steps:
  - id: s1-found
    text: The task is on the list
    on_violation: { error: not_found, http: 404 }
  - id: s2-hand
    text: The task is handed to its reader

interfaces:
  rest:
    transport: http_rest
    method: POST
    path: /tasks/{id}:hand
    responses: [200, 404]
  ui:
    transport: ui
    screen: TaskPanel
    control: button[data-action="hand"]
    before:
      - shows: The task is ready to hand over
        where: "[data-field=status]"
    covers_outcomes:
      handed: null
      not_found: null

data:
  entities: [task]
provenance: none
reversibility: irreversible
---

A list of one line, refused as it is in an outcome: one line is written as the pair itself.
