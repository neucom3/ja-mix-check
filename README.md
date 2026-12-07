# ja-mix-check

Detect **foreign-language leakage in Japanese LLM output** — Simplified or
Traditional Chinese characters, Korean hangul, Cyrillic, and whole English
sentences hiding inside Japanese answers — and score how bad it is.

Local LLMs and fine-tunes sometimes switch languages mid-answer, especially
in Japanese, where a model's Chinese training data bleeds through. Eyeballing
every output does not scale; this checker does it in one command, and can
compare several models (or quantizations) on the same prompt side by side.

Single file, Python standard library only. No network, no accounts.

## Usage

```sh
python3 ja_mix_check.py output.txt
python3 ja_mix_check.py model_a.txt model_b.txt model_c.txt   # compare
cat output.txt | python3 ja_mix_check.py -                     # stdin
python3 ja_mix_check.py --json output.txt                      # machine-readable
```

Exit code is `1` when a hard leak is found, `0` when clean — usable as a
gate in an evaluation script.

Example (from [examples/mixed_simplified.txt](examples/mixed_simplified.txt)):

```
== examples/mixed_simplified.txt ==
letters: 97  hard leaks: 7  mix score: 7.216%
breakdown: hiragana 35, katakana 6, kanji 49
LEAK Simplified-only chars: 们×1 这×1 个×1 为×1 请×1 发×1 给×1
    line 2: 我们需要重新考虑这个方案，因为它的成本太高了。请把最新的文件发给我。
```

## How it works

Kanji and Chinese hanzi share most Unicode codepoints, so characters alone
cannot be separated by block. The checker instead uses **marker characters**:
characters whose Simplified (or Traditional) form differs from the Japanese
form — 们/这/说/请 (simplified-only), 們/這/麼/嗎 (traditional-only) — plus
unambiguous scripts (hangul, cyrillic).

- **Hard leaks** — marker characters, hangul, cyrillic. Counted into the
  mix score: `hard-leak characters / all letters × 100`.
- **Latin usage** — English-looking words and latin-dominant lines are
  reported as *information only*. Loanwords and tech terms are normal in
  Japanese; a full English sentence is shown as a latin-dominant line so
  you can judge.

The marker lists are heuristics, not a proof. Every hit is printed with
its line number and the surrounding text, so a human makes the final call.
False positives are possible for rare kyujitai usage; false negatives are
possible when leaked Chinese happens to use only shared characters.

Requires Python 3.9+.

## 日本語

ローカル LLM の日本語出力に混ざる**外国語の混入を検出する**道具です。

- 簡体字・繁体字にしかない字（マーカー文字）、ハングル、キリル文字を
  「確実な混入」として数え、混入率（mix score）を出します
- 英単語と、行全体が英語になっている箇所は「情報」として別に表示します
  （外来語や技術用語は正常なので、点数には入れません）
- 複数ファイル渡せば、モデルや量子化ごとの出力を並べて比較できます
- 混入があれば終了コード 1（評価スクリプトのゲートに使えます）

漢字と漢字（簡体・繁体）はコードポイントの大半を共有するため、完全な
判定はできません。だからこそ、ヒットした字と行を全部見せて、最後の判断は
人ができる形にしてあります。

```sh
python3 ja_mix_check.py 出力.txt
python3 ja_mix_check.py モデルA.txt モデルB.txt
```

## License

MIT — see [LICENSE](LICENSE).
