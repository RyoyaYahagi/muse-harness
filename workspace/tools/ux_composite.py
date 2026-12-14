#!/usr/bin/env python3
"""変更前後のスクリーンショットを左右に並べた1枚の比較画像を作る。

使い方:
  ux_composite.py --before <dir> --after <dir> --out <dir> [--files a.png b.png ...]

--files を省略すると、before と after の両方にある同名 PNG 全てを対象にする。
左に「変更前」、右に「変更後」のラベルを付け、高さを揃えて並べる。
出力名は <元名>-compare.png。片側にしか無いファイルはスキップして報告する。
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc",
]
LABEL_H = 64
PAD = 16
DIVIDER = 4


def load_font(size):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def compose(before_path, after_path, out_path):
    b = Image.open(before_path).convert("RGB")
    a = Image.open(after_path).convert("RGB")
    h = max(b.height, a.height)
    def fit(img):
        if img.height == h:
            return img
        w = round(img.width * h / img.height)
        return img.resize((w, h), Image.LANCZOS)
    b, a = fit(b), fit(a)
    W = b.width + DIVIDER + a.width + PAD * 2
    H = h + LABEL_H + PAD
    canvas = Image.new("RGB", (W, H), (255, 255, 255))
    canvas.paste(b, (PAD, LABEL_H))
    canvas.paste(a, (PAD + b.width + DIVIDER, LABEL_H))
    d = ImageDraw.Draw(canvas)
    d.rectangle([PAD + b.width, LABEL_H, PAD + b.width + DIVIDER, LABEL_H + h],
                fill=(200, 200, 200))
    font = load_font(36)
    d.text((PAD + 8, 12), "変更前", fill=(60, 60, 60), font=font)
    d.text((PAD + b.width + DIVIDER + 8, 12), "変更後", fill=(60, 60, 60), font=font)
    canvas.save(out_path, dpi=(72, 72))
    return out_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", required=True)
    ap.add_argument("--after", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--files", nargs="*", default=None)
    args = ap.parse_args()

    before_dir = os.path.expanduser(args.before)
    after_dir = os.path.expanduser(args.after)
    out_dir = os.path.expanduser(args.out)
    os.makedirs(out_dir, exist_ok=True)

    if args.files:
        names = args.files
    else:
        names = sorted(
            set(os.listdir(before_dir)) & set(os.listdir(after_dir))
        )
    made, skipped = [], []
    for name in names:
        if not name.endswith(".png"):
            continue
        bp = os.path.join(before_dir, name)
        apath = os.path.join(after_dir, name)
        if not (os.path.exists(bp) and os.path.exists(apath)):
            skipped.append(name)
            continue
        out = os.path.join(out_dir, name.replace(".png", "-compare.png"))
        compose(bp, apath, out)
        made.append(out)
    for m in made:
        print(f"作成: {m}")
    for s in skipped:
        print(f"スキップ（片側のみ）: {s}")
    print(f"比較画像: {len(made)} 件")
    return 0 if made else 1


if __name__ == "__main__":
    sys.exit(main())
