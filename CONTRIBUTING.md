# Contributing to CutKit

Thanks for helping. CutKit is MIT-licensed, and every merged pull request is credited to its author on GitHub.

## Good first contributions

| What | Where | Size |
|---|---|---|
| A new ad recipe (a business type we don't cover yet) | `recipes/` | one JSON file |
| A fix or clearer wording in the docs | `README.md`, `docs/` | a few lines |
| A Chinese or Malay translation of a doc | `docs/`, `README.zh-CN.md` | one file |
| A bug you hit, with the command and the error | an issue first, then a fix | small |

Issues labelled **good first issue** are picked to need no knowledge of the code.

## Adding a recipe

1. Copy a file in `recipes/` (for example `hiring_20s.json`) and rename it `<business>_<seconds>s.json`.
2. Change `name`, `use_when`, `questions`, `music` and the `beats`. Each beat says what is on screen (`visual`), the words (`text`), how long it lasts (`dur`) and how the text moves (`anim`).
3. Keep the beat durations adding up to the length in the file name.
4. Describe real, honest selling points. No made-up prices, reviews or claims.

## Before you open a pull request

```bash
python3 -m pip install pillow numpy imageio-ffmpeg
python3 -m unittest discover -s tests
python3 scripts/selftest.py
```

Both should finish without a failure. GitHub runs the same checks on Windows and Ubuntu when you open the pull request.

## Rules

- One change per pull request, with a short description of what it does and how you checked it.
- No footage, music or fonts you don't have the right to share. Generated media follows the terms of the tool that made it.
- No API keys, tokens or customer data in any file.
- Small fixes are welcome. Spam, padded or auto-generated pull requests are closed.

## Questions

Open an issue. Students of the BrandUp Academy masterclass can also ask in the course.
