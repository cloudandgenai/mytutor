# 07 MyTutor offline MVP (built)

Status: built 2026-12-28. **Supersedes 06** and the parts of 03–05 it conflicts with. Scope: Grade 8 CBSE maths, local use.

## Flow
chapter → lesson → learn (book page + read aloud → worked example) or question.

question → student writes → photo / typed / spoken steps → student confirms unsure lines → line check →
mistake underlined + right line shown and spoken → help ladder → corrected → oral check → progress.

## Parts
| Part | Where | How |
|---|---|---|
| Line check | `domain/checker.py` | SymPy: each line must equal the one before; finds the first wrong line |
| Cause | `domain/mistakes.py` | 11 wrong-move rules + slip types, each confirmed by algebra; else `unknown` |
| Correction | `domain/correct.py` | which terms are wrong, and the right line; always equal to the line before. `teaching.corrections: hint` asks a question first instead |
| Editor | `web/src/ui/Work.tsx`, `spans.ts`, `copy.ts` | one text box, a step per line; wrong terms underlined in place; formulas copy and paste as typed maths |
| Diya | `domain/tutor.py`, `content/tutor.yaml` | help: test numbers → area picture → example → reminder → together; no wording repeats until all are used |
| Oral check | `domain/tutor.py` | predict, spot a friend's mistake, say why, solve a new one |
| Book | `adapters/pdf_reader.py`, `domain/book.py` | PDF → questions + passages; keyword search (BM25) |
| Lessons | `domain/lessons.py` | large headings → chapter number/title, `6.1`-style lessons, topics; page → lesson; a lesson starting low on a page doesn't own its questions |
| Learn | `domain/read_aloud.py`, `web/src/ui/Learn.tsx` | page picture (pdfium); whole sentences only are read, formulas in words; figures and lone formulas stay in the picture |
| Ask about a page | `domain/guide.py` | maths in the question → checked or worked by algebra (book questions: idea only) → example → sentence again + lesson idea → best book sentences (BM25; half the words must match; this page first) → says it does not know |
| Photo | `adapters/page_image.py`, `onnx_reader.py` | OpenCV lines → pix2text-mfr-1.5 (ONNX) |
| Speech | `web/src/speech` | Whisper base.en in the browser; device voice, or Kokoro by config |
| LLM switch | `compose.py`, `adapters/claude.py` | `engines.tutor` / `engines.photo` = `offline` or `llm` |
| Storage | `adapters/sqlite_store.py` | one SQLite file: questions, passages, lessons, progress |

## Rules
- Algebra decides right or wrong. Neither the book nor an LLM can overrule it.
- The photo reader never sees the expected answer. Low certainty → the student must confirm the line.
- Words and drawings in a photo are skipped (3 doubtful symbols, or 1 near-zero one) and the student is told how many.
- Heard maths goes to the text box for checking first; plain words are sent at once.
- An LLM reply that gives the answer away or states a false identity is dropped for the offline wording.
- Book questions: `verified` (book = algebra), `computed` (no usable book answer), `discuss` (open), `flagged` (mismatch; parent list only).

- Chapters saved before lessons existed are read again at start from `data/books`; progress stays. Raise `READER` in `lessons.py` to have all read again.

## Progress
`new` → `needs_help` → `with_help` / `alone` → `understood` (oral check ≥ 2/3, no step shown by Diya) → `mastered`
(understood again on a later day). Never drops. Equations have no oral check, so they stop at `alone`.

## Measured
| Check | Result |
|---|---|
| Generated answers, 17 questions × 50 | 850/850 judged as intended |
| Public handwriting samples, single lines | 36/60 (60%) right first time; 42 flagged; 0 wrong unflagged. **Goal was 80%** |
| Chapter 6 PDF | 29 verified, 8 computed, 21 discuss, 4 flagged; ~30 s |
| Lessons in chapters 1, 6, 7 | 13/13 found with title and pages; 0 false |
| Photo reading | ~1.3 s a line on the build laptop |

## Not tested yet
Real student notebooks, a real child's voice, a physical Android phone, a paid LLM call.

## Next
0. Learn: remember the last page read.
1. Collect ~30 real notebook photos (with consent) → measure → tune, or set `photo: llm`.
2. Add practice files for more chapters: `content/chapterN.yaml`. Geometry and word problems need new checkers.
3. Before going public: accounts, privacy review for minors, input limits, wording review.
