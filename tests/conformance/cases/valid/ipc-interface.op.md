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
  window:
    transport: ipc
    command: hand_task

data:
  entities: [task]
provenance: none
reversibility: irreversible
---

An operation of a desktop application: a window calls the command `hand_task` in the process beside
it, and there is no HTTP. `ipc` is the transport, `command` the name it is registered under.
