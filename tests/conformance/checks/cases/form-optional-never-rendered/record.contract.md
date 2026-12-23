---
usedesign_form: 1
id: sample.record.card
screen: RecordCard
entity: record
presents:
  - field: record-name
    shows: the record's name
  - field: save-error
    at_least: 0
    when_rule: after a save the server refused
    shows: why the record was not saved
    when: [editing, refused]
controls:
  - control: undo
    at_least: 0
    shown_when: [editing, refused]
    shown_when_rule: after the first change
    calls: null
---

Neither `save-error` nor `undo` is in any state of the inventory. The lines let them be absent, and a
name misspelt would read exactly the same.
