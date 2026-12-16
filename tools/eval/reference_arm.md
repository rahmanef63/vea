# Reference Memory Instructions (Arm B — `B_reference`)

Adapted from basic markdown topic save/recall/forget instructions in
`hanfang/claude-memory-skill` at commit `c290e3eea033aede1617efdb5b7ad2f58ee0b415`.
Original project: https://github.com/hanfang/claude-memory-skill

MIT License — Copyright (c) 2024 hanfang/claude-memory-skill. Permission is
hereby granted, free of charge, to any person obtaining a copy of this software
and associated documentation files (the "Software"), to deal in the Software
without restriction, including without limitation the rights to use, copy,
modify, merge, publish, distribute, sublicense, and/or sell copies of the
Software, and to permit persons to whom the Software is furnished to do so,
subject to inclusion of this copyright and permission notice in all copies or
substantial portions of the Software.

## Storage model

- Keep memory as plain markdown organized into topic files.
- `core` summaries hold one-line entries and pointers to topic files.
- Each saved entry is an atomic, dated entry under a topic.
- The user can inspect and edit all memory files directly.

## Saving

- Save durable user or project facts when the user asks you to remember them
  or when they are clearly reusable context.
- Write one atomic entry per fact under the relevant topic, with a date.
- Do not store transient instructions or secrets as durable memory.

## Recall

- For a specific question, search/read only the relevant topic entries.
- Prefer deterministic, inspectable recall over guessing.
- Do not dump unrelated topics into the answer.

## Forgetting

- When the user asks to forget a topic or entry, delete that topic file or
  remove that entry and update any pointer.
- Confirm what was removed and leave unrelated entries untouched.
