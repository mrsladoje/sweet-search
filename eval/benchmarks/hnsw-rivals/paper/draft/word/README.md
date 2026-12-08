# MDPI Word file of the paper

The Word file is built from the LaTeX in `draft/`, in the format of the MaxSim paper's Word file
(MDPI template, MDPI_* styles, three-line tables, MDPI front and back matter). The LaTeX is the source:
change the `.tex` files and rebuild; never edit text in the `.docx`.

```
bash word/build.sh [TEMPLATE] [JOURNAL] [VOLUME]
```

- `TEMPLATE`: an MDPI Word template (OOXML `.dot`/`.dotx`/`.docx`). Default: `mathematics-template.dot` in this
  folder, MDPI's official Mathematics template (downloaded 2026-11-30 from mdpi-res.com). To switch journals, pass that journal's template; nothing else changes.
- `JOURNAL`: journal name in the running header and footer (default `Mathematics`). `VOLUME`: the volume number
  next to it (default: as in the template).
- Output: `word/Evaluating-Vector-Search-at-Fixed-Retrieval-Quality-<JOURNAL>.docx`. `KEEP=1` keeps the work folder.
- Needs pandoc 3.x, pdftoppm (poppler), python3 and zip. Run `mktex.py` and `figures.py` first.

| File | Role |
|---|---|
| `prep.py` | flattens `main.tex`: inputs, table wrappers, `\nm` numbers, the paper's macros, MDPI numbering, `\ref` |
| `bibfix.py` | adapts `refs.bib` to the MDPI citation style |
| `mdpi.csl` | MDPI citation style (official CSL repository, CC BY-SA 3.0) |
| `assemble.py` | moves pandoc's output into the template: styles, tables, figures, footnote, front and back matter |
| `front.json` | what the LaTeX does not hold: article type, author block, keywords, MSC codes, back-matter texts, abbreviations (only those the text uses are printed) |
| `verify.py` | numbers of the Word file against the LaTeX PDF, per section |
| `sheet.py` | contact sheets of rendered pages (`sheet.py DIR N` over `DIR/pg-*.jpg`) |

Check a build: render with LibreOffice (`soffice --headless --convert-to pdf`), look at the pages, and run
`verify.py` on the `pdftotext` output of the LaTeX PDF built with figures blanked
(`\renewcommand{\includegraphics}[2][]{}` before `\begin{document}` in a copy of `draft/`).

Journal-specific parts that the template brings and the build does not change: the journal logo in the first-page
header (an image), the volume number unless `VOLUME` is given, and the template name in `docProps/app.xml`.
