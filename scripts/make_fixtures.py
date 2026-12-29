"""Makes the files used by the tests: a notebook page (ruled paper, a handwriting font, slight tilt and shadow) and a
small made-up textbook with two chapters, laid out like the NCERT one."""

import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = "C:/Windows/Fonts/segoepr.ttf"


def page(lines: list[str], tilt: float) -> np.ndarray:
    picture = Image.new("RGB", (1200, 900), (243, 241, 234))
    pen = ImageDraw.Draw(picture)
    for y in range(110, 900, 70):
        pen.line((0, y, 1200, y), fill=(170, 195, 225), width=2)
    pen.line((130, 0, 130, 900), fill=(230, 150, 150), width=3)
    big, small = ImageFont.truetype(FONT, 72), ImageFont.truetype(FONT, 42)
    for n, line in enumerate(lines):
        x, y, raised = 190, 130 + n * 190, False
        for c in line:
            if c == "^":
                raised = True
                continue
            font = small if raised else big
            pen.text((x, y - 4 if raised else y), c, font=font, fill=(35, 45, 110))
            x, raised = x + int(font.getlength(c)) + 6, False
    image = cv2.cvtColor(np.array(picture), cv2.COLOR_RGB2BGR)
    turn = cv2.getRotationMatrix2D((600, 450), tilt, 1)
    image = cv2.warpAffine(image, turn, (1200, 900), borderValue=(80, 90, 100))
    return (image * np.linspace(1, 0.7, 1200)[None, :, None]).astype(np.uint8)


Line = tuple[int, int, str]  # height on the page, size (14 and up is bold), text
FIRST: list[list[Line]] = [
    [(730, 38, "7"), (690, 30, "SHARING AND"), (655, 30, "SCALING"),
     (600, 12, "This chapter is about sharing things and making them larger."), (560, 16, "7.1 Equal Shares"),
     (535, 14, "Sharing by Multiplying"), (510, 12, "Think of five boxes that hold the same number of pens."),
     (490, 12, "How many pens are there in all of the boxes?"), (40, 10, "101")],
    [(740, 12, "Sharing and Scaling"), (700, 12, "Every box gets one more pen, so the total grows by five."),
     (300, 16, "7.2 Bigger Shares"), (275, 12, "Now the boxes themselves are made larger than before."),
     (40, 10, "102")],
    [(700, 12, "5 + 5 = 10"), (40, 10, "103")],
    [(740, 14, "Page No. 101"), (715, 12, "1. Expand 5(x + 1)"), (690, 12, "Ans. 5x + 5"),
     (665, 12, "2. Why is it fair?"),
     (640, 12, "Ans. All get the same"), (600, 14, "Page No. 103"), (575, 12, "1. Expand 4(y + 2)"),
     (550, 12, "Ans. 4y + 8")],
]
SECOND: list[list[Line]] = [
    [(730, 38, "8"), (690, 30, "TILES"), (600, 12, "Tiles can cover a floor without leaving any gaps."),
     (40, 10, "121")],
]


def book_pdf(pages: list[list[Line]]) -> bytes:
    kids = " ".join(f"{5 + 2 * i} 0 R" for i in range(len(pages)))
    objects = ["<</Type/Catalog/Pages 2 0 R>>", f"<</Type/Pages/Kids[{kids}]/Count {len(pages)}>>",
               "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
               "<</Type/Font/Subtype/Type1/BaseFont/Helvetica-Bold>>"]
    escape = str.maketrans({"(": r"\(", ")": r"\)"})
    for i, lines in enumerate(pages):
        text = "\n".join(f"BT /F{2 if size >= 14 else 1} {size} Tf 72 {y} Td ({words.translate(escape)}) Tj ET"
                         for y, size, words in lines)
        objects += [f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 600 800]/Contents {6 + 2 * i} 0 R"
                    "/Resources<</Font<</F1 3 0 R/F2 4 0 R>>>>>>",
                    f"<</Length {len(text)}>>\nstream\n{text}\nendstream"]
    out, places = b"%PDF-1.4\n", []
    for i, body in enumerate(objects, 1):
        places.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode()
    table = "".join(f"{p:010} 00000 n \n" for p in places)
    return out + (f"xref\n0 {len(places) + 1}\n0000000000 65535 f \n{table}"
                  f"trailer<</Root 1 0 R/Size {len(places) + 1}>>\n"
                  f"startxref\n{len(out)}\n%%EOF\n").encode()


if __name__ == "__main__":
    cv2.imwrite(str(Path(sys.argv[1]) / "notebook.jpg"), page(["(a+b)(a+b)", "=a^2+b^2"], 1.5), [1, 88])
    (Path(sys.argv[1]) / "book.pdf").write_bytes(book_pdf(FIRST + SECOND))
