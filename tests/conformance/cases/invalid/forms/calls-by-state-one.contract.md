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
    shown_when: [adding]
    calls:
      adding: sample.record.add
---

A map of one state says what the id alone says.
