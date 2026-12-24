# Fuzz: questions nobody thought of

The [conformance corpus](../conformance/) and the [fixtures](../fixtures/) hold the mistakes somebody
has met or imagined. The two scripts here make mistakes by rule, by the thousand, and ask one thing
about each: **do the TypeScript reference and the Python prototype say the same?** There is no
expected verdict in them. When the two disagree, one of them is wrong, and which one is read in
[SPEC.md](../../SPEC.md).

| Script | What it does | How much |
|---|---|---|
| `fields.py` | Takes a small repository both accept and spoils one field of one document at a time: a value of another YAML type in its place, or no field at all. Compares `validate`, `validate --no-schema` and `check`, line for line. Walks every field, so nothing in it is random | 6035 cases |
| `globs.py` | Grows a random tree of files and expands random patterns over it, as `cards` and `forms` are expanded. The seed is printed; the same seed asks the same questions | 20 seeds, up to 400 patterns each |

Both exit with 1 when an answer differs or an implementation crashes, and with 2 when they could not
ask: the implementation is not built, or the repository the cases are made of is not accepted.

**Not asked by default: the three inventories** (routes, storage, forms). Neither implementation
checks the shape of an inventory before it reads one, so a spoiled inventory ends in a crash or in two
different texts: 519 of 952 cases in 1.14.0. A run that failed on them every time would hide what is
new. Name the document to ask about it: `python tests/fuzz/fields.py routes`.

## Running

```bash
(cd impl/typescript && npm ci && npm run build)
python tests/fuzz/fields.py --sample 100        # a taste; every case starts two processes or more
python tests/fuzz/fields.py card --only quota   # the cases of one field
python tests/fuzz/globs.py --seed 7
```

The full run belongs on GitHub: **Actions → fuzz → Run workflow**
([`fuzz.yml`](../../.github/workflows/fuzz.yml)). It also runs on a pull request that changes these
scripts. It is not part of `conformance`: it takes far longer than the corpora, and what it
finds is a new case for them, not a reason to hold up an unrelated change.

## When it finds something

1. Decide by the specification which implementation is wrong; if the specification does not say, that
   is the finding.
2. Write the case into the corpus or into `tests/fixtures/validate-cli/`, where it runs on every pull
   request. A difference that lives only here will be found again by whoever runs it next.
3. Fix the implementation.

A field added to the format belongs in the documents at the top of `fields.py`: a field that is not
there is a field nobody spoils.
