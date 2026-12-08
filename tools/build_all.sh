#!/usr/bin/env bash
# Regenerate every deliverable from the traces, in dependency order.
#
#     bash tools/build_all.sh
#
# Run this after any further sweep progress. Nothing here is hand-edited:
# the numbers flow traces -> summary.json -> tables/figures -> PDF, DOCX, PPTX,
# so a figure in the deck cannot disagree with a table in the report.
set -u

ROOT="C:/Users/Gautam Lasgotra/Music/Project"
MIKTEX="/c/Users/Gautam Lasgotra/AppData/Local/Programs/MiKTeX/miktex/bin/x64"
cd "$ROOT" || exit 1

echo "== 1. results from traces =="
python tools/make_results.py || exit 1
python tools/make_litreview_evidence.py || exit 1

echo
echo "== 2. literature review (PDF) =="
(
  export PATH="$MIKTEX:/usr/bin:/c/Windows/system32:/c/Windows"
  cd docs/report/litreview || exit 1
  latexmk -pdf -interaction=nonstopmode litreview.tex > build.log 2>&1
  echo "  errors        : $(grep -cE '^! ' build.log)"
  echo "  undefined refs: $(grep -c undefined litreview.log)"
  echo "  pages         : $(pdfinfo litreview.pdf | awk '/^Pages/{print $2}')"
)

echo
echo "== 3. project report (PDF) =="
bash docs/report/build.sh 2>&1 | sed -n '2,12p'

echo
echo "== 4. Word versions =="
python tools/tex2docx.py litreview
python tools/tex2docx.py report

echo
echo "== 5. viva deck =="
node tools/build_deck15.js

echo
echo "== deliverables =="
for f in \
  "docs/report/report.pdf" \
  "docs/report/ARBITER_Project_Report.docx" \
  "docs/report/litreview/litreview.pdf" \
  "docs/report/litreview/ARBITER_Literature_Review.docx" \
  "docs/report/ARBITER_Viva_Deck.pptx" ; do
  if [ -f "$f" ]; then
    printf "  %-52s %6s KB\n" "$f" "$(du -k "$f" | cut -f1)"
  else
    printf "  %-52s MISSING\n" "$f"
  fi
done
