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

The two states send each other's operations. Every operation sent is one the control names somewhere,
so only a comparison state by state sees it.
