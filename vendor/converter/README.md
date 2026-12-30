# converter

Convert Bangla Classic ANSI to Unicode. Text and
documents. No GUI.

**Forward only.** The Unicode -> ANSI reverse direction
(reverse document conversion,
`--to-ansi`/`--direction ansi`, exact-code patch) was removed
entirely in 0.6.0.

License: AGPL-3.0-or-later. Copyright (C) 2026 Arnab Das.
Bundled Noto Serif Bengali W94 fonts are under the SIL Open Font
License 1.1 (see `src/converter/fonts/OFL.txt`).

## Install

```sh
pip install .
```

## Text

```python
from converter import convert_text

convert_text("wbwØ©avq evsjv")     # ANSI -> Unicode: নির্দ্বিধায় বাংলা
```

`convert_text(text, keep_latin=[...])` keeps listed English words
as typed during conversion.

## Syllable grammar (conditional argument, not a proof of correctness)

`GRAMMAR.md` defines valid ANSI text formally: token classes,
EBNF productions for a syllable (pre-base sign, consonant
cluster, reph, post signs, nasals), junction rules, and a
unique-segmentation argument.  The induction there is
conditional: IF the grammar and table match real Classic ANSI
spelling, conversion distributes over syllables.  It does not
prove the grammar/table themselves correct — that evidence is
the hand-checked real-word tests (`tests/test_real_words.py`)
and the sample-document benchmark.  Do not call this proven.

```python
from converter import parse_ansi_syllables, convert_text_syllabic

[s.unicode for s in parse_ansi_syllables("wbwØ©avq")]
# ['নি', 'র্দ্বি', 'ধা', 'য়']
convert_text_syllabic("wbwØ©avq") == convert_text("wbwØ©avq")
```

The canonical syllable inventory is finite: 46,656 clusters
(length <= 3) x 2 (reph) x 11 (vowel sign) x 4 (nasal)
= 4,105,728 syllables, plus 252 variant glyph spellings.
Run the exhaustive check with:

```sh
python tools/exhaustive_syllables.py --max-cluster 3
```

## Documents

PDF or DOCX in; PDF, DOCX, EPUB, Markdown or printable HTML
out, layout measured from the source, tables, pictures,
headers/footers/footnotes preserved, W94 fonts embedded.

```python
from converter import convert_file, convert_pdf, convert_docx

convert_file("book.pdf", "out/", formats=("pdf", "docx", "epub", "md", "html"))
```

Font override: `font_dir=` / `CONVERTER_FONT_DIR` / `--font-dir`.

## CLI

```sh
echo 'wbwØ©avq' | converter
converter book.pdf -f pdf docx epub md html -o out/
python -m converter notes.txt
```

## Design checklist

One layout first: Classic ANSI only. Real sample
documents were used as the conversion benchmark; sample files
themselves are not redistributed with this package.

- **Safe input.** Word/PDF font names decide what is Classic ANSI text.
  Legacy text files are read with encoding detection (BOM,
  UTF-16, UTF-8, Windows-1252, Latin-1 fallback) so no character
  is lost: `decode_legacy_bytes`, `read_legacy_text`.
- **English separation.** By font name in documents,
  `keep_latin=[...]` words, or `⟦...⟧` markers in plain text
  (kept as typed, markers removed). Only the Classic ANSI parts are
  converted.
- **One table.** `ANSI_TO_UNICODE_TABLE` is the single
  ANSI -> Unicode mapping, including all variant spellings and
  multi-character sequences; the scanner matches longest first.
  Bullet/ellipsis slots are context-sensitive (see GRAMMAR.md).
- **Reordering.** ি/ে/ৈ (and two-part ো/ৌ) move after the
  consonant cluster, ে+া joins to ো, ে+ৗ joins to ৌ, and reph
  (র্) moves before the cluster.  Reph `©` is typed after the
  letter/cluster/sign it sits on (সর্বত্র `me©Î`, ভর্তা `fZv©`),
  with no exception before ত্র/ক্ষ/half-forms.  Bullet `•` is
  ঙ্ only before ক/খ/গ/ঘ/ম-initial units, else ৈ (অবৈধ
  `A•ea`).  র letter + য-ফলা is র‍্য with ZWJ (র‍্যাব `i¨ve`).
- **Standard forms.** Output is NFC: ড় = ড+়, ঢ় = ঢ+়,
  য় = য+় everywhere; ৎ is its own letter (U+09CE, code `r`),
  never ত+hasanta.
- **Diagnostics.** Unknown codes pass through unchanged but are
  flagged, never silently guessed:

  ```python
  from converter import convert_text_with_diagnostics
  text, problems = convert_text_with_diagnostics("Kvv")
  # problems: [Diagnostic(kind='repeated_vowel_sign', ...)]
  ```

  Kinds: `unknown_code`, `repeated_vowel_sign`,
  `orphan_vowel_sign`, `unclosed_marker`, `stray_marker`.
  CLI: `--diagnostics`, `--strict`.
- **Tests.** `tests/test_checklist.py` covers উৎসব, হঠাৎ,
  ভর্ৎসনা, স্ব, স্ত্র, ম্ম, কর্মী, কৌশল character by character;
  `tests/test_syllables.py` runs the exhaustive syllable
  inventory (cluster <= 2 in-suite), variant spellings, unique
  segmentation and random valid-text equivalence.

## Improving

Group failures by pattern (unknown code, reordering, conjunct,
font separation, encoding, layout), fix one rule at a time, add a
test for that pattern, then rerun the whole suite plus the sample
benchmark before shipping. Diagnostics output is the grouping
tool for text-level failures: run `--diagnostics` over a corpus
and count kinds.
