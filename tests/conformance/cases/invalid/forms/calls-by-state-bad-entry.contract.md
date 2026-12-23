---
usedesign_form: 1
id: demo.record.card
screen: RecordCard
entity: record
presents:
  - field: record-name
    shows: the record's name
controls:
  - control: save
    shown_when: [adding, editing]
    calls:
      adding: [sample.record.add]
      editing: sample.record.revise
---

The value for `adding` is a list of one. Inside the map `calls` keeps the rules it has outside.
