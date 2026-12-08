# Word version for MDPI Algorithms

`MaxSim-LIRK-Bench-Algorithms.docx` is the paper in the MDPI *Algorithms* Word template. It is
built from the LaTeX in `../`, which stays the source of truth: never edit text in Word; change the
LaTeX (or `../analysis/mktex.py` for a number) and rebuild.

## Rebuild

```bash
eval/maxsim-bench/paper/word/build.sh
```

Run the LaTeX pipeline first (`../README.md`: `mktex.py`, `figures.py`, then the PDF), because the
build reads `numbers.tex`, `tables/*.tex`, `figures/*.pdf`, `sections/*.tex` and the `.bib` files.
It needs `python3`, `pandoc` (tested with 3.12.1), `pdftoppm`, `zip` and `unzip`, and takes a few
seconds. Intermediate files go to `build/` (ignored by git).

## Files

| file | role |
|---|---|
| `build.sh` | the one command: figures to PNG (300 dpi), `prep.py`, `bibfix.py`, pandoc with citeproc, `assemble.py`, zip |
| `prep.py` | flattens the LaTeX: resolves `\nm{}` and the paper's macros, numbers sections, tables, figures and deviation items in MDPI form (Appendix A, Table A1), resolves every `\ref`; writes `body.tex`, `abstract.tex`, `availability.tex`, `labels.json` |
| `bibfix.py` | adapts `refs.bib` + `refs-own.bib` to the MDPI citation style (URL and access date fields) |
| `assemble.py` | moves pandoc's output into the template with MDPI styles: front matter, tables, captions, figures, back matter, abbreviations, references |
| `algorithms-template.dot` | the MDPI Algorithms template (copy of the file MDPI distributes) |
| `mdpi.csl` | the MDPI citation style from the official CSL repository (CC BY-SA 3.0, licence in its header) |

## What is not in the LaTeX

The front and back matter that MDPI requires and the LaTeX does not hold are strings in
`assemble.py`: the author block, keywords, Author Contributions, Funding,
Acknowledgments, Conflicts of Interest and the Abbreviations list. The Data Availability Statement
is the Availability paragraph of the LaTeX conclusion. The formatting (template, page layout,
styles, table look, captions, header and footer) is that of the first Word version of the paper
(October 2026), which the same code built.

Differences from the LaTeX PDF by design: tables and figures in the appendices are numbered A1, A2,
... (MDPI), citations are numbered by first appearance, and signed numbers inside tables are plain
text.
