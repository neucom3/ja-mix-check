#!/usr/bin/env python3
"""ja_mix_check.py — detect foreign-language leakage in Japanese LLM output.

Local LLMs (and some fine-tunes) sometimes leak Simplified/Traditional
Chinese characters, Korean hangul, or whole English sentences into Japanese
answers. This tool scans a text file (or stdin) and reports:

  - hard leaks: hangul, cyrillic, and marker characters that exist only in
    Simplified or only in Traditional Chinese (curated lists, see below)
  - latin usage: English-looking words and latin-dominant lines (reported
    as information — loanwords and tech terms are normal in Japanese)
  - a mix score: hard-leak characters / all letters, in percent

Kanji and Chinese hanzi share most codepoints, so character identity alone
cannot separate them. The marker lists are the practical workaround: they
hold characters whose Simplified (or Traditional) form differs from the
Japanese form, e.g. 们/这/说 (simplified) or 們/這/麼 (traditional). The
lists are heuristics — every hit is printed with its line, so judge for
yourself.

Usage:
  ja_mix_check.py FILE [FILE ...]     # '-' reads stdin
  ja_mix_check.py out_a.txt out_b.txt # compare several outputs side by side
  ja_mix_check.py --json FILE

Exit code: 1 if any hard leak is found in any input, else 0.
Python 3.9+, standard library only.
"""

import argparse
import json
import re
import sys
from collections import Counter

# Characters used in Simplified Chinese whose Japanese form differs.
SIMPLIFIED_MARKERS = set(
    "们这么个时为说过还让给对从样间实现点开关进远运达选题问"
    "单员团党军农办务势动历压厌厂广厅县变"
    "语读写听话认识记许论设访证评试该详诚够买卖产亲义丰"
    "书长门飞马鱼鸟龙龟爱乐车东发复备头见观觉览计订讲谈"
    "谋谢谁请课调谅质责败购贴贵贷费资赏赖赛赞赠赢赶趋跃"
)
# Characters used in Traditional Chinese whose Japanese form differs.
TRADITIONAL_MARKERS = set("們這麼裡呢吧嗎臺灣")
# NOTE: many Traditional forms are also Japanese kyujitai, so the
# traditional list is deliberately limited to high-signal markers
# (pronouns, particles and Taiwan/HK-specific forms).

HANGUL = re.compile(r"[가-힣ᄀ-ᇿꥠ-꥿]")
CYRILLIC = re.compile(r"[Ѐ-ӿ]")
LATIN_WORD = re.compile(r"[A-Za-z][A-Za-z'\-]*[A-Za-z]|[A-Za-z]")
LETTER = re.compile(
    r"[぀-ゟ゠-ヿ一-鿿가-힣A-Za-zЀ-ӿ]"
)


def classify(ch):
    o = ord(ch)
    if 0x3040 <= o <= 0x309F:
        return "hiragana"
    if 0x30A0 <= o <= 0x30FF or 0x31F0 <= o <= 0x31FF:
        return "katakana"
    if ch in SIMPLIFIED_MARKERS:
        return "simplified_marker"
    if ch in TRADITIONAL_MARKERS:
        return "traditional_marker"
    if 0x4E00 <= o <= 0x9FFF:
        return "kanji"
    if HANGUL.match(ch):
        return "hangul"
    if CYRILLIC.match(ch):
        return "cyrillic"
    if ch.isascii() and ch.isalpha():
        return "latin"
    return "other"


HARD_CATEGORIES = ("simplified_marker", "traditional_marker", "hangul",
                   "cyrillic")


def analyze(text):
    counts = Counter()
    hits = {c: Counter() for c in HARD_CATEGORIES}
    for ch in text:
        cat = classify(ch)
        counts[cat] += 1
        if cat in hits:
            hits[cat][ch] += 1

    latin_words = Counter(w.lower() for w in LATIN_WORD.findall(text)
                          if len(w) >= 2)
    latin_lines = []
    for lineno, line in enumerate(text.splitlines(), 1):
        letters = LETTER.findall(line)
        if len(letters) >= 8:
            latin = sum(1 for c in letters if classify(c) == "latin")
            if latin / len(letters) > 0.6:
                latin_lines.append(lineno)

    total_letters = sum(counts[c] for c in
                        ("hiragana", "katakana", "kanji", "latin")
                        + HARD_CATEGORIES)
    hard = sum(counts[c] for c in HARD_CATEGORIES)
    score = (hard / total_letters * 100) if total_letters else 0.0

    examples = {}
    lines = text.splitlines()
    for cat in HARD_CATEGORIES:
        if hits[cat]:
            chars = set(hits[cat])
            ex = [f"{i}: {ln.strip()[:60]}"
                  for i, ln in enumerate(lines, 1)
                  if chars & set(ln)][:3]
            examples[cat] = ex

    return {
        "counts": dict(counts),
        "hard_leak_chars": hard,
        "total_letters": total_letters,
        "mix_score_pct": round(score, 3),
        "hits": {c: dict(h.most_common()) for c, h in hits.items() if h},
        "latin_words_top": latin_words.most_common(10),
        "latin_dominant_lines": latin_lines[:10],
        "examples": examples,
    }


def fmt_report(name, r):
    out = [f"== {name} =="]
    out.append(f"letters: {r['total_letters']}  "
               f"hard leaks: {r['hard_leak_chars']}  "
               f"mix score: {r['mix_score_pct']}%")
    c = r["counts"]
    parts = [f"{k} {c[k]}" for k in
             ("hiragana", "katakana", "kanji", "latin") if c.get(k)]
    if parts:
        out.append("breakdown: " + ", ".join(parts))
    labels = {"simplified_marker": "Simplified-only chars",
              "traditional_marker": "Traditional-only chars",
              "hangul": "Hangul", "cyrillic": "Cyrillic"}
    for cat in HARD_CATEGORIES:
        if cat in r["hits"]:
            chars = " ".join(f"{ch}×{n}" for ch, n in r["hits"][cat].items())
            out.append(f"LEAK {labels[cat]}: {chars}")
            for ex in r["examples"].get(cat, []):
                out.append(f"    line {ex}")
    if r["latin_words_top"]:
        words = " ".join(f"{w}×{n}" for w, n in r["latin_words_top"])
        out.append(f"latin words (info): {words}")
    if r["latin_dominant_lines"]:
        out.append("latin-dominant lines (info): "
                   + ", ".join(map(str, r["latin_dominant_lines"])))
    if not r["hard_leak_chars"]:
        out.append("verdict: no hard leaks")
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(prog="ja_mix_check.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("files", nargs="+", help="text files, or - for stdin")
    p.add_argument("--json", action="store_true", help="emit JSON")
    args = p.parse_args(argv)

    results = {}
    any_leak = False
    for name in args.files:
        if name == "-":
            text = sys.stdin.read()
            label = "<stdin>"
        else:
            with open(name, encoding="utf-8", errors="replace") as f:
                text = f.read()
            label = name
        r = analyze(text)
        results[label] = r
        if r["hard_leak_chars"]:
            any_leak = True

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for label, r in results.items():
            print(fmt_report(label, r))
    return 1 if any_leak else 0


if __name__ == "__main__":
    sys.exit(main())
