"""How often the local model reads a handwritten line correctly.

  eval_reader.py read FOLDER FIRST LAST   run the model, cache its raw text (slow; run parts side by side)
  eval_reader.py score FOLDER             score the cached text (instant)
"""

import json
import re
import sys
import time
from pathlib import Path

import cv2

from mytutor.adapters.onnx_reader import ModelConfig, OnnxLineReader
from mytutor.domain.expr import MathError, parse_line, same, symbols
from mytutor.domain.reading import understand

sys.stdout.reconfigure(encoding="utf-8")
command, folder = sys.argv[1], Path(sys.argv[2])
labels = json.loads((folder / "labels.json").read_text())

if command == "read":
    first, last = int(sys.argv[3]), int(sys.argv[4])
    reader = OnnxLineReader(ModelConfig(Path("data/models/pix2text-mfr-1.5")))
    begin, raw = time.time(), {}
    for i in range(first, min(last, len(labels))):
        raw[i] = reader.read(cv2.imread(str(folder / f"{i:03}.jpg")))
    (folder / f"raw_{first:03}.json").write_text(json.dumps(raw))
    print(f"{len(raw)} lines in {time.time() - begin:.0f}s")
    sys.exit()

right = total = silent = flagged = 0
for file in sorted(folder.glob("raw_*.json")):
    for i, (raw_text, certainty) in json.loads(file.read_text()).items():
        label = labels[int(i)]
        if re.search(r"sin|cos|tan|ln|log|lim|e\^", label):
            continue  # not Grade 8
        try:
            truth = parse_line(label)
        except MathError:
            continue
        reading = understand(raw_text, certainty, {s for part in truth for s in symbols(part)}, 0.9)
        try:
            got = parse_line(reading.text)
            ok = len(got) == len(truth) and all(same(a, b) for a, b in zip(got, truth, strict=True))
        except MathError:
            ok = False
        total, right, flagged = total + 1, right + ok, flagged + (not reading.sure)
        silent += reading.sure and not ok
        if not ok:
            print("SURE" if reading.sure else "ask ", label, " -> ", reading.text)
print(f"RESULT {right}/{total} right first time ({right / total:.0%}); {flagged} flagged to check; "
      f"{silent} wrong without a flag")
