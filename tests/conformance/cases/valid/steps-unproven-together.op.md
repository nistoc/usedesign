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
  - id: s2-free
    text: Nobody has taken it
    on_violation: { error: taken, http: 409 }
  - id: s3-hand
    text: The task is handed to its reader

interfaces:
  rest:
    transport: http_rest
    method: POST
    path: /tasks/{id}:hand
    responses: [200, 404, 409]
  ui:
    transport: ui
    screen: TaskPanel
    control: button[data-action="hand"]

data:
  entities: [task]
provenance: none
reversibility: irreversible
---

Three steps without a test. One finding names them all, in the order of the card: 97 steps of 24
cards written ahead of their tests printed 97 lines.
