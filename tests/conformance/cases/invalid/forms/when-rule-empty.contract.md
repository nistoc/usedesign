---
usedesign_form: 1
id: demo.record.card
screen: RecordCard
entity: record
presents:
  - field: record-name
    shows: the record's name
  - field: save-error
    at_least: 0
    when_rule: ""
    shows: why the record was not saved
---

An empty rule: the key is there and says nothing.
