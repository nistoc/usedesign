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
      editing: [sample.record.revise, sample.record.publish]
      reading: null
---

One button that adds a record in one state, edits it in another and sends nothing in the third.
`calls` names each state of `shown_when` once; a value is what `calls` holds elsewhere — an id, a
chain or null.
