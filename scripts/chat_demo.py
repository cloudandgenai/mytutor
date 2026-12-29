"""A quick text conversation with Diya: chat_demo.py QUESTION STEP...   ('w:' lines are written work)"""

import sys
from pathlib import Path

import yaml

from mytutor.domain.question import Question, kind_of, skill_of
from mytutor.domain.tutor import Session, Tutor

sys.stdout.reconfigure(encoding="utf-8")
start, *steps = sys.argv[1:]
kind = kind_of(start)
tutor = Tutor(yaml.safe_load(Path("content/tutor.yaml").read_text(encoding="utf-8")))
session = Session("demo", Question("demo", "6", start, start, kind, skill=skill_of(kind, start)))
reply = tutor.greet(session)
for step in [*steps, ""]:
    for beat in reply.beats:
        print("  Diya:", beat.show, "   [", beat.say, "]", [a["type"] for a in beat.board] or "")
    print("       ", reply.choices, session.stage, session.expect.answer if session.expect else "")
    if step:
        print("YOU:", step)
        written = step.startswith("w:")
        reply = tutor.look_at(session, step[2:].split(";")) if written else tutor.hear(session, step)
