# MyTutor

An offline Grade 8 (CBSE) maths tutor. The student works in a notebook, shows it to the camera or says the steps,
and Diya finds the first wrong line, works out the likely cause, and helps with questions, drawings and examples.

## Run

Needs Windows, Python 3.11 or 3.12, and Node 20+.

```
setup.bat          once: packages, offline models (about 200 MB), web app
start.bat          opens http://localhost:8020 in the browser
start.bat phone    also prints an https address for an Android phone on the same Wi-Fi
```

The phone warns once about the certificate, because this computer made it. Choose Advanced, then Proceed. If the page
doesn't open, allow Python through the Windows firewall for private networks. In phone mode, anyone on that Wi-Fi can
open the app, so use it at home only.

The student chooses a chapter, then a lesson. **Learn this lesson** shows the book pages while Diya reads them aloud, then
works an example. The student can stop and ask about the page, typed or spoken. Or choose a question from that lesson and start.

Chapter 6 practice questions are built in. To add the book, use **Add a chapter** on the home page with an NCERT chapter
PDF (up to 40 MB). The chapter number, title and lessons are found in the PDF. A PDF with several chapters works too, at
about half a minute per chapter.

## Switch to an LLM

Edit `config/mytutor.yaml`, then set `ANTHROPIC_API_KEY` and restart:

```yaml
engines:
  tutor: llm    # rewords Diya's replies and answers open questions
  photo: llm    # reads the notebook photo
```

Each can be switched on its own. Algebra still decides what is right, and a failed call falls back to the offline
engine. With `llm`, the photo or the student's words go to the provider; with `offline`, nothing leaves the computer.

## Hints instead of answers

By default a mistake is marked and the right line is shown. To make Diya ask a leading question first, set
`teaching.corrections: hint` in `config/mytutor.yaml`.

## Check

```
.venv\Scripts\python -m pytest -n 4 --cov      unit tests, 100% coverage
.venv\Scripts\python -m pytest -m model        the real handwriting model
.venv\Scripts\ruff check src scripts tests & .venv\Scripts\mypy
cd web & npm run typecheck & npm run coverage & npm run e2e     needs Google Chrome
```

Design and measured accuracy: [Docs/07_mytutor_offline_mvp.md](Docs/07_mytutor_offline_mvp.md).
