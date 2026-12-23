---
usedesign_form: 1
id: demo.record.card
screen: RecordCard
entity: record
presents:
  - field: record-name
    shows: the record's name
  - field: save-error
    when_rule: after a save the server refused
    shows: why the record was not saved
---

`when_rule` says the element is there only sometimes, and without `at_least: 0` the line requires it
in every state. The two contradict; check 5 would hold the element to the stricter one in silence.
