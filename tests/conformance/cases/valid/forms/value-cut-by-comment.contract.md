---
usedesign_form: 1
id: demo.note.card
screen: NoteCard
entity: note
presents:
  - field: note-text
    shows: the text of the note
    note: Agreed on ticket #83; until then the field was read only
controls:
  - control: save
    calls: null
    behaviour: "saves the note, ticket #84"
---

A contract is read by the same parser and loses the same half of a sentence.
