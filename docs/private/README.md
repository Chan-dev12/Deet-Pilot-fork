# docs/private — local-only material

Everything in this folder **except this README** is git-ignored (see the root `.gitignore`).
It is kept on team members' machines only and must never be pushed.

## What belongs here

| Path | Content |
|---|---|
| `proposal/09368.pptx.pdf` | The original Techgium proposal deck (10 slides). Its content is restated in [`../product/overview.md`](../product/overview.md), so a clone without this folder still has the product idea. |
| `mentor/` (create when needed) | Mentor-provided rule summaries (`MRS-nnn`) of licensed standards (API 610, API 682, ASME B73.1), sanitised client material, anything under NDA. |
| `notes/` (create when needed) | Personal working notes. |

## Rules (also in `AGENTS.md`)

1. Never copy text from this folder into committed files, code, tests, prompts or commit messages.
   Committed rules may only *reference* an MRS id (e.g. `MRS-004`) and paraphrase what the mentor approved for publication.
2. Never make a file in this folder a required input to the build, tests or demo. A missing `docs/private/` is normal.
3. Never place real client documents anywhere else in the repository.
