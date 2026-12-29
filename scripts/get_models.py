"""Downloads the offline models once (about 200 MB). Running it again only fetches what is missing."""

import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "data" / "models"
HAND = ("breezedeus/pix2text-mfr-1.5", ROOT / "pix2text-mfr-1.5",
        ["encoder_model.onnx", "decoder_model.onnx", "tokenizer.json"])
EAR = ("onnx-community/whisper-base.en", ROOT / "speech" / "onnx-community" / "whisper-base.en",
       ["config.json", "generation_config.json", "preprocessor_config.json", "tokenizer.json", "tokenizer_config.json",
        "onnx/encoder_model_quantized.onnx", "onnx/decoder_model_merged_quantized.onnx"])


def fetch(job: tuple[str, Path, str]) -> str:
    repo, folder, name = job
    target = folder / name
    if target.is_file():
        return f"have  {name}"
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    with urllib.request.urlopen(f"https://huggingface.co/{repo}/resolve/main/{name}", timeout=60) as source:
        size = int(source.headers.get("Content-Length") or 0)
        with part.open("wb") as out:
            while block := source.read(1 << 20):
                out.write(block)
    if size and part.stat().st_size != size:
        part.unlink()
        raise OSError(f"{name}: the download was cut short, please run this again")
    part.replace(target)
    return f"saved {name}"


if __name__ == "__main__":
    jobs = [(repo, folder, name) for repo, folder, names in (HAND, EAR) for name in names]
    try:
        with ThreadPoolExecutor(3) as pool:
            for line in pool.map(fetch, jobs):
                print(line, flush=True)
    except OSError as error:
        sys.exit(f"Download failed: {error}")
