"""Pull screenshots and notes out of a Claude Code session transcript."""
import base64
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw


def extract(transcript, out, first=0, last=None):
    """Save every distinct image as NNNN_<line>.jpg|png, plus log.txt. Returns the count."""
    out = Path(out)
    (out / "img").mkdir(parents=True, exist_ok=True)
    seen, n = set(), 0
    with open(transcript, encoding="utf8") as src, open(out / "log.txt", "w", encoding="utf8") as log:
        for i, line in enumerate(src):
            if i < first or (last is not None and i > last):
                continue
            row = json.loads(line)
            if row.get("type") not in ("user", "assistant"):
                continue
            blocks = (row.get("message") or {}).get("content")
            if isinstance(blocks, str):
                blocks = [{"type": "text", "text": blocks}]
            clock = (row.get("timestamp") or "")[11:19]
            for b in blocks or []:
                if b.get("type") == "text":
                    log.write(f"\n#{i} {clock} {row['type'].upper()}: {b['text']}\n")
                elif b.get("type") == "tool_use":
                    log.write(f"#{i} {clock} CALL {b['name']} {json.dumps(b['input'], ensure_ascii=False)[:700]}\n")
                elif b.get("type") == "tool_result" and isinstance(b.get("content"), list):
                    for x in b["content"]:
                        if x.get("type") != "image" or "data" not in x.get("source", {}):
                            continue
                        raw = base64.b64decode(x["source"]["data"])
                        key = hashlib.sha1(raw).digest()
                        if key in seen:
                            continue
                        seen.add(key)
                        n += 1
                        name = f"{n:04d}_{i}.{'png' if raw[:4] == bytes([137, 80, 78, 71]) else 'jpg'}"
                        (out / "img" / name).write_bytes(raw)
                        log.write(f"   IMG {name}\n")
    return n


def sheets(folder, cols=4, rows=5, w=480, h=300):
    """Contact sheets of folder/img, numbered, so the useful screenshots are quick to find."""
    folder = Path(folder)
    files = sorted((folder / "img").iterdir())
    (folder / "sheets").mkdir(exist_ok=True)
    made = []
    for s in range(0, len(files), cols * rows):
        page = Image.new("RGB", (w * cols, h * rows))
        draw = ImageDraw.Draw(page)
        for j, f in enumerate(files[s:s + cols * rows]):
            pic = Image.open(f).convert("RGB")
            pic.thumbnail((w, h - 14))
            x, y = j % cols * w, j // cols * h
            page.paste(pic, (x, y + 14))
            draw.text((x + 2, y + 1), f.stem, fill="yellow")
        made.append(folder / "sheets" / f"s{s // (cols * rows):02d}.jpg")
        page.save(made[-1], quality=80)
    return made
