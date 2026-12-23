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

Both are also there in `saved`, which neither line names. A floor of nought lets an anchor be
absent; it does not let it appear anywhere.
