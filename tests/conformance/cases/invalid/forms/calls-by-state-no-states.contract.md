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
    calls:
      adding: sample.record.add
      editing: sample.record.revise
---

A map with no `shown_when` beside it: there is no list of states to hold its keys to.
