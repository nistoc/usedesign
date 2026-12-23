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
      adding: sample.record.revise
      editing: sample.record.add
      reading: null
---

`adding` runs an operation that departs from `editing`. The contract and the card disagree, and the
finding names the state of the map.
