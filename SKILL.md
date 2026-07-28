---
name: contact-cadence
description: Compare the rhythm you intended to keep with each contact against when you last actually spoke, and name the relationships that are overdue or have gone quiet. Trigger when the user says "/contact-cadence", "who have I gone quiet with", "who am I overdue with", "check my network", "who should I reach out to", or hands over a contact list with cadences.
---

# Contact Cadence

Relationships lapse by omission. Nobody decides to stop talking to someone; the gap
widens until reaching out feels awkward. This makes the gap visible while it is still
small.

## Inputs

A contact list. Per entry it reads a **name**, a **cadence** (`every 2 weeks`,
`every month`, `quarterly`), a **last contact** date, and optionally `importance`
(`high` / `medium` / `low`) and a short `context` note.

## How to run it

```
python scripts/contact_cadence.py --input contacts.json --outdir out/contact-cadence
```

`--as-of 2026-07-27` pins today so a run is reproducible.

## What it detects

- `CT002` **gone quiet** - more than four intervals since contact. High for important
  people, medium otherwise.
- `CT001` **overdue** - past two intervals.
- `CT003` a contact with an intended rhythm and no record of a conversation ever.
- `CT004` a contact with no cadence at all, which is how relationships quietly lapse.

## How to read the result

`sections.contacts` is sorted by importance, then by how long it has been. Each row
carries the cadence, expected interval, last contact, days since, and a status:
`in rhythm`, `overdue`, `gone quiet`, `never recorded`, or `no cadence`.

## Limits - state these when you report

- Only what you logged is visible. A conversation that happened and was never recorded
  looks identical to one that never happened.
- Cadence is a stated intention, not an obligation. Overdue against an aspirational
  rhythm is a prompt to fix the rhythm, not the relationship.

## Guardrails

Never sends anything, drafts anything, or contacts anyone. It names people; reaching
out stays a human act. No network. No cloud writes.
