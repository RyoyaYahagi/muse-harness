#!/usr/bin/env python3
"""意図しない外国語文字（文字体系）の混入チェック（決定論）。

日本語文を書くときに、キリル文字・ハングル・アラビア文字など、
想定外の文字体系の単語が紛れ込む事故を、送信前の機械検査で止める。

使い方:
  lang_mix_check.py --draft draft.txt [--allow allow.txt] [--allow-script Greek] [--strict]

設計:
- 許可する文字体系: 日本語（ひらがな・カタカナ・漢字）、ラテン文字
  （英単語・略語・固有名詞は日本語文に通常混ざるため）、数字・記号・句読点
- 検出する文字体系: キリル、ギリシャ、アルメニア、ジョージア、ヘブライ、
  アラビア、シリア、タイ、デーヴァナーガリー、ベンガル、タミル、テルグ、
  カンナダ、マラヤーラム、ラオ、チベット、ミャンマー、クメール、モンゴル、
  ハングル（音節・字母）、エチオピア、チェロキー
- 連続した2文字以上の混入を1件として報告する（行番号・列・該当文字列・体系名）。
  --strict では1文字でも報告する（数式のギリシャ文字などの単独使用も拾う）
- コードブロック（```...```）・インラインコード（`...`）・URL の中身は検査対象外
  （マスクしてから走査する。位置は元のまま数える）
- 意図的な引用は --allow ファイル（1行1語、その語をそのまま書く）か
  --allow-script <体系名> で許可できる

混入が1件でもあれば exit 1。

限界（機械では検出できないもの）:
- 漢字圏の混入: 中国語（簡体字・繁体字）の多くは漢字と文字体系を共有するため、
  文字だけでは日本語の漢字と区別できない
- ラテン文字で書かれた外国語（ローマ字化されたロシア語、英語に見える他言語の語など）
- 日本語として読めるが意味が違う語への化け（同音・類形の置換）
これらは復唱と人の目視で受ける。
"""
import argparse
import re
import sys

# (体系名, [(開始, 終了), ...])
FOREIGN_RANGES = [
    ("Greek", [(0x0370, 0x03FF), (0x1F00, 0x1FFF)]),
    ("Cyrillic", [(0x0400, 0x04FF), (0x0500, 0x052F), (0x2DE0, 0x2DFF), (0xA640, 0xA69F)]),
    ("Armenian", [(0x0530, 0x058F)]),
    ("Hebrew", [(0x0590, 0x05FF)]),
    ("Arabic", [(0x0600, 0x06FF), (0x0750, 0x077F), (0x08A0, 0x08FF), (0xFB50, 0xFDFF), (0xFE70, 0xFEFF)]),
    ("Syriac", [(0x0700, 0x074F)]),
    ("Thaana", [(0x0780, 0x07BF)]),
    ("Devanagari", [(0x0900, 0x097F)]),
    ("Bengali", [(0x0980, 0x09FF)]),
    ("Gurmukhi", [(0x0A00, 0x0A7F)]),
    ("Gujarati", [(0x0A80, 0x0AFF)]),
    ("Oriya", [(0x0B00, 0x0B7F)]),
    ("Tamil", [(0x0B80, 0x0BFF)]),
    ("Telugu", [(0x0C00, 0x0C7F)]),
    ("Kannada", [(0x0C80, 0x0CFF)]),
    ("Malayalam", [(0x0D00, 0x0D7F)]),
    ("Thai", [(0x0E00, 0x0E7F)]),
    ("Lao", [(0x0E80, 0x0EFF)]),
    ("Tibetan", [(0x0F00, 0x0FFF)]),
    ("Myanmar", [(0x1000, 0x109F)]),
    ("Georgian", [(0x10A0, 0x10FF)]),
    ("HangulJamo", [(0x1100, 0x11FF), (0x3130, 0x318F), (0xA960, 0xA97F), (0xD7B0, 0xD7FF)]),
    ("Ethiopic", [(0x1200, 0x137F)]),
    ("Cherokee", [(0x13A0, 0x13FF)]),
    ("Khmer", [(0x1780, 0x17FF)]),
    ("Mongolian", [(0x1800, 0x18AF)]),
    ("HangulSyllables", [(0xAC00, 0xD7AF)]),
]


def script_of(ch):
    cp = ord(ch)
    for name, ranges in FOREIGN_RANGES:
        for lo, hi in ranges:
            if lo <= cp <= hi:
                return name
    return None


def mask_ignored(text):
    """コードブロック・インラインコード・URL を空白でマスクする（改行と長さは保持）。"""
    chars = list(text)

    def blank(start, end):
        for i in range(start, min(end, len(chars))):
            if chars[i] != "\n":
                chars[i] = " "

    # fenced code block
    for m in re.finditer(r"```.*?```", text, flags=re.DOTALL):
        blank(m.start(), m.end())
    masked = "".join(chars)
    # inline code
    for m in re.finditer(r"`[^`\n]*`", masked):
        blank(m.start(), m.end())
    masked = "".join(chars)
    # URLs
    for m in re.finditer(r"https?://[^\s<>\)\]]+", masked):
        blank(m.start(), m.end())
    return "".join(chars)


def find_mixins(text, strict=False, allowed_scripts=None, allowed_words=None):
    allowed_scripts = allowed_scripts or set()
    allowed_words = allowed_words or set()
    masked = mask_ignored(text)
    hits = []
    i = 0
    while i < len(masked):
        name = script_of(masked[i])
        if name is None or name in allowed_scripts:
            i += 1
            continue
        j = i
        while j < len(masked) and script_of(masked[j]) == name:
            j += 1
        token = masked[i:j]
        min_len = 1 if strict else 2
        if len(token) >= min_len and token not in allowed_words:
            line = text.count("\n", 0, i) + 1
            line_start = text.rfind("\n", 0, i) + 1
            col = i - line_start + 1
            hits.append((line, col, name, token))
        i = j
    return hits


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", required=True)
    ap.add_argument("--allow", default=None, help="許可する語を1行1語で書いたファイル")
    ap.add_argument("--allow-script", action="append", default=[], help="許可する体系名（複数可）")
    ap.add_argument("--strict", action="store_true", help="1文字の混入も報告する")
    args = ap.parse_args()

    with open(args.draft, encoding="utf-8") as f:
        draft = f.read()
    allowed_words = set()
    if args.allow:
        with open(args.allow, encoding="utf-8") as f:
            allowed_words = {line.strip() for line in f if line.strip()}

    hits = find_mixins(
        draft,
        strict=args.strict,
        allowed_scripts=set(args.allow_script),
        allowed_words=allowed_words,
    )
    for line, col, name, token in hits:
        print(f"混入（{name}）: {line}行{col}列 「{token}」")
    if hits:
        print(f"NG: 意図しない文字体系の混入が {len(hits)} 件")
        return 1
    print("OK: 意図しない文字体系の混入なし")
    return 0


if __name__ == "__main__":
    from check_ledger import finish
    sys.exit(finish("lang_mix_check", main()))
