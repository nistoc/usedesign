---
usedesign_form: 1
id: sample.record.card
screen: RecordCard
entity: record
presents:
  - field: record-name
    shows: the record's name
controls:
  - control: save
    shown_when: [adding, editing, reading]
    calls:
      adding: sample.record.add
      editing: [sample.record.revise, sample.record.publish]
      reading: null
---

No card describes `sample.record.publish`, the second step of the chain `editing` runs.
