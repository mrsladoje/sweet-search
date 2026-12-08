#!/usr/bin/env bash
# Rebuild MaxSim-LIRK-Bench-Algorithms.docx (MDPI Algorithms format) from the LaTeX in ../
# usage: eval/maxsim-bench/paper/word/build.sh        (about 10 s; needs python3, pandoc, pdftoppm, zip, unzip)
# Run mktex.py, figures.py and the LaTeX build first (../README.md): this script reads numbers.tex,
# tables/*.tex, figures/*.pdf, sections/*.tex and the .bib files, and never edits them.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
PAPER=$(dirname "$HERE")
B=$HERE/build
rm -rf "$B"; mkdir -p "$B/fig" "$B/out"
# figures as PNG at 300 dpi
for f in "$PAPER"/figures/*.pdf; do
  pdftoppm -png -r 300 -singlefile "$f" "$B/fig/$(basename "$f" .pdf)"
done
# flatten the LaTeX (numbers, macros, MDPI numbering, cross-references)
python3 -I "$HERE/prep.py" "$PAPER" "$B" "$B/fig"
# references for the MDPI citation style
cat "$PAPER/refs.bib" "$PAPER/refs-own.bib" > "$B/refs-all.bib"
python3 -I "$HERE/bibfix.py" "$B/refs-all.bib" "$B/refs-mdpi.bib"
cd "$B"
CSL=(--citeproc --bibliography=refs-mdpi.bib --csl="$HERE/mdpi.csl")
pandoc -f latex -t docx "${CSL[@]}" -o body.docx body.tex
pandoc -f latex -t docx "${CSL[@]}" --metadata=suppress-bibliography=true -o abstract.docx abstract.tex
pandoc -f latex -t docx -o availability.docx availability.tex
for x in body abstract availability; do mkdir "${x}x"; (cd "${x}x" && unzip -q "../$x.docx"); done
# the MDPI template (a copy of algorithms-template.dot), rewritten with the converted text
(cd out && unzip -q "$HERE/algorithms-template.dot")
python3 -I "$HERE/assemble.py" out bodyx abstractx availabilityx labels.json out
DOCX=$HERE/MaxSim-LIRK-Bench-Algorithms.docx
rm -f "$DOCX"
(cd out && zip -q -X -D -r "$DOCX" '[Content_Types].xml' _rels docProps word)   # -D: no folder entries
echo "abstract: $(wc -w < abstract.txt | tr -d ' ') words"
echo "wrote $DOCX"
