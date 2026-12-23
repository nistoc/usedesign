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
    when_rule: after a save the server refused, until the next key press
    shows: why the record was not saved
    when: [editing]
  - field_pattern: "tag-*"
    at_least: 0
    when_rule: when the record has tags
    shows: one tag of the record
controls:
  - control: undo
    at_least: 0
    shown_when: [editing]
    shown_when_rule: after the first change, while there is something to undo
    calls: null
---

One element and one control that are there only sometimes. `at_least: 0` lets each be absent, and
the words say when it is there. Before round 37 the only way to write this was a family of one,
`save-error*`: a star that also matches a name misspelt, and a control nobody compares.
