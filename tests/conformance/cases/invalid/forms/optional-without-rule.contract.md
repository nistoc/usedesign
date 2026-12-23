---
usedesign_form: 1
id: demo.record.card
screen: RecordCard
entity: record
presents:
  - field: record-name
    shows: the record's name
  - field: save-error
    at_least: 0
    shows: why the record was not saved
controls:
  - control: undo
    at_least: 0
    shown_when: [editing]
    calls: null
---

`at_least: 0` with no words beside it, on an element and on a control. The line lets the anchor be
absent and leaves nobody able to say when it should be there.
