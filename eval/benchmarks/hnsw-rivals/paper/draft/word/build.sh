#!/bin/bash
# The MDPI Word file of the paper, rebuilt from the LaTeX in draft/ (the LaTeX is the source; never edit the .docx).
#   bash word/build.sh [TEMPLATE] [JOURNAL] [VOLUME]
# TEMPLATE  an MDPI Word template (.dot/.dotx/.docx, OOXML); default: mathematics-template.dot next to this script
#           (MDPI's official Mathematics template, downloaded 2026-11-30 from mdpi-res.com)
# JOURNAL   journal name for the running header and footer (default: Mathematics); the logo image of the first-page
#           header comes from TEMPLATE and is not changed
# VOLUME    volume number next to the journal name (default: unchanged from TEMPLATE)
# KEEP=1 keeps the work folder (flattened LaTeX, pandoc output, unzipped package) for inspection.
# Needs: pandoc (3.x), pdftoppm (poppler), python3, zip. Run mktex.py and figures.py first (draft/numbers.tex,
# draft/tables/, draft/figures/ current); this script does not touch them.
set -euo pipefail
H=$(cd "$(dirname "$0")" && pwd); D=$(cd "$H/.." && pwd)
TEMPLATE=${1:-${TEMPLATE:-$H/mathematics-template.dot}}
JOURNAL=${2:-${JOURNAL:-Mathematics}}
VOLUME=${3:-${VOLUME:-14}}   # Mathematics 2026 = volume 14
OUTFILE=${OUTFILE:-$H/Evaluating-Vector-Search-at-Fixed-Retrieval-Quality-$JOURNAL.docx}
PY=${PY:-python3}
W=$(mktemp -d "${TMPDIR:-/tmp}/annword.XXXXXX")
[ -f "$TEMPLATE" ] || { echo "template not found: $TEMPLATE" >&2; exit 1; }

# figures: PNG at 300 dpi from the PDFs
mkdir -p "$W/fig"
for f in "$D"/figures/*.pdf; do pdftoppm -r 300 -png -singlefile "$f" "$W/fig/$(basename "$f" .pdf)"; done

# LaTeX -> flat LaTeX (numbers, macros, numbering, references resolved), then pandoc
$PY -I "$H/prep.py" "$D" "$W" "$W/fig"
$PY -I "$H/bibfix.py" "$D/refs.bib" "$W/refs.bib"
CSL="$H/mdpi.csl"
(cd "$W" && pandoc -f latex -t docx --citeproc --bibliography=refs.bib --csl="$CSL" -o body.docx body.tex)
(cd "$W" && pandoc -f latex -t docx --citeproc --bibliography=refs.bib --csl="$CSL" --metadata=suppress-bibliography=true -o abstract.docx abstract.tex)
for x in body abstract; do mkdir -p "$W/$x"; (cd "$W/$x" && unzip -q ../$x.docx); done

# the template, filled
mkdir -p "$W/out"; (cd "$W/out" && unzip -q "$TEMPLATE")
$PY -I "$H/assemble.py" "$W/out" "$W/body" "$W/abstract" "$H/front.json" "$W/title.txt" "$JOURNAL" "$VOLUME"
rm -f "$OUTFILE"; (cd "$W/out" && zip -q -X -D -r "$OUTFILE" '[Content_Types].xml' _rels docProps word)
if [ -n "${KEEP:-}" ]; then echo "work files kept in $W"; else rm -rf "${W:?}"; fi
echo "wrote $OUTFILE"
