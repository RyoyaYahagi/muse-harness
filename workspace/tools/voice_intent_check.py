#!/usr/bin/env python3
"""voice_intent_check.py — 音声入力文の「意図の形」を文単位で機械判定する.

音声入力では文末の「？」が落ちやすく、仮説・問いが断定文の見た目で届く。
このチェックは、文を次の4種に分類して、読み手（エージェント）が
仮説を前提として採用してしまう事故を減らすための決定論的な下請け。

- 疑問: 「？」「?」で終わる
- 疑問らしい: 「？」は無いが、疑問詞または疑問系の文末表現を含む
- 仮説: 推量マーカー（かな・気がする・思うけど等）を含む
- 断定形: 上記のどれにも当たらない

限界（重要）: これは「形」の判定であって意味の判定ではない。
推量マーカー自体が誤変換で消えた文は断定形に分類される。
また「何か」のような疑問詞の非疑問用法は「疑問らしい」に寄る。
最終判断は読み手が行い、前提が変わる場面では本人に確認する。

使い方: voice_intent_check.py <file> | echo "文" | voice_intent_check.py
出力: 文ごとに [分類] 文 を出し、最後に集計を出す。
"""

import re
import sys

# 疑問詞（文頭〜文中）。非疑問用法もあるため「疑問らしい」の候補止まり。
INTERROGATIVES = [
    "なぜ", "どうして", "どうやって", "どうすれば", "どうなる",
    "どんな", "どのくらい", "どれくらい", "何が", "何を", "何に",
    "何で", "何の", "いつ", "どこ", "だれ", "誰", "どれ", "どの",
    "どう", "何",
]
# 疑問系の文末表現
QUESTION_ENDINGS = [
    "だろうか", "でしょうか", "んですか", "ますか", "ですか",
    "じゃないか", "ないか", "かな", "かね", "か",
]
# 推量・仮説マーカー
HEDGE_MARKERS = [
    "気がする", "気がして", "と思うけど", "と思って", "と感じる",
    "かもしれない", "かも", "っぽい", "みたい", "はず",
    "じゃないかな", "かなって", "かなー",
]


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？!?])\s*|\n+", text)
    return [p.strip() for p in parts if p and p.strip()]


def classify(sentence: str) -> str:
    s = sentence.rstrip()
    if s.endswith(("？", "?")):
        return "疑問"
    body = s.rstrip("。！!")
    for end in QUESTION_ENDINGS:
        if body.endswith(end):
            return "疑問らしい"
    for w in INTERROGATIVES:
        if w in body:
            return "疑問らしい"
    for m in HEDGE_MARKERS:
        if m in body:
            return "仮説"
    return "断定形"


def main() -> int:
    if len(sys.argv) > 1:
        with open(sys.argv[1], encoding="utf-8") as f:
            text = f.read()
    else:
        text = sys.stdin.read()
    counts = {"疑問": 0, "疑問らしい": 0, "仮説": 0, "断定形": 0}
    for sent in split_sentences(text):
        label = classify(sent)
        counts[label] += 1
        print(f"[{label}] {sent}")
    print("---")
    print("集計: " + " / ".join(f"{k} {v}" for k, v in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
