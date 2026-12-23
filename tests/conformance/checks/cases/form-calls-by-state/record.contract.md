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

One button, three states: it adds, it revises and publishes, it sends nothing. Each state is compared
with its own entry of `calls`. `sample.record.revise` departs from `editing`, and only that state of the
map runs it — judged against all three, it would conflict with `adding` and `reading`.
