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
      adding: sample.record.add
      editing: sample.record.revise
      edited: null
---

The map names `edited`, a third state that `shown_when` does not list. Either the button is there in a
state the line does not name, or the name is misspelt; the entry would be read by nobody.
