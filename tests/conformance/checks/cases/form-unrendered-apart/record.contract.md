---
usedesign_form: 1
id: sample.record.card
screen: RecordCard
entity: record
presents:
  - field: record-name
    shows: the record's name
  - field: record-owner
    shows: who owns the record
    when: [saved, archived, locked]
controls:
  - control: archive
    shown_when: [saved]
    calls: null
---

Two states were never rendered, and what was rendered differs twice: the owner and the button are
missing from `saved`.
