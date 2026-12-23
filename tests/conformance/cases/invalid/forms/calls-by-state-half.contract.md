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
    shown_when: [adding, editing, reading]
    calls:
      adding: sample.record.add
      editing: sample.record.revise
---

`shown_when` lists three states and the map names two. What the button calls in `reading` is left
unsaid; null would say it calls nothing.
