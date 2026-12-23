---
usedesign_form: 1
id: sample.record.card
screen: RecordCard
entity: record
presents:
  - field: record-name
    shows: the record's name
    when: [saved]
  - field_pattern: "tag-*"
    at_least: 0
    shows: one tag of the record
    when: [saved, archived]
  - field: archive-note
    at_least: 0
    when_rule: when the archivist left one
    shows: why the record was archived
    when: [archived]
controls:
  - control_pattern: "tag-remove-*"
    at_least: 0
    shown_when: [saved, archived]
    calls: null
---

Two families and one element with `at_least: 0` name the state `archived`, which the inventory never
rendered. They require nothing there or anywhere, so the finding is a warning that says nothing was
compared; a state misspelt would read the same, so it is not silence.
