#!/usr/bin/env bash
# Build the report and check it, rather than only compiling it.
#
# The clean PATH is not decoration. This machine has a broken entry on PATH
# (a directory that does not exist where MiKTeX expects one), and MiKTeX walks
# PATH when it starts: with the inherited environment, latexmk aborts with
# "MiKTeX cannot retrieve attributes for the directory ..." before it reads a
# single line of TeX. Replacing PATH with the three directories actually needed
# avoids it.
set -u

MIKTEX="/c/Users/Gautam Lasgotra/AppData/Local/Programs/MiKTeX/miktex/bin/x64"
export PATH="$MIKTEX:/usr/bin:/c/Windows/system32:/c/Windows"

cd "$(dirname "$0")" || exit 1

echo "== building =="
latexmk -pdf -interaction=nonstopmode report.tex > build.log 2>&1
STATUS=$?

ERRORS=$(grep -cE "^! " build.log)
UNDEF=$(grep -c "undefined" report.log 2>/dev/null | head -1 | tr -dc "0-9")
UNDEF=${UNDEF:-0}
# Anything over 3pt past the margin is visible on the page.
BADBOX=$(grep -E "Overfull \\\\hbox \([0-9]+\.[0-9]+pt" report.log 2>/dev/null \
         | sed -E 's/.*\(([0-9]+)\.[0-9]+pt.*/\1/' | awk '$1 > 3' | wc -l)

echo "== checks =="
echo "  latexmk exit      : $STATUS"
echo "  TeX errors        : $ERRORS"
echo "  undefined refs    : $UNDEF"
echo "  overfull > 3pt    : $BADBOX"

if [ -f report.pdf ]; then
  PAGES=$(pdfinfo report.pdf 2>/dev/null | awk '/^Pages/{print $2}')
  [ -z "$PAGES" ] && PAGES="?"
  echo "  pages             : $PAGES  (the format allows at most 40)"
  echo "  size              : $(du -k report.pdf | cut -f1) KB"
fi

if [ "$ERRORS" -gt 0 ]; then
  echo
  echo "== first errors =="
  grep -E "^! " -A3 build.log | head -30
fi

# Single quotes: in double quotes bash expands $2 before awk sees it, which
# made this count nothing and abort under `set -u`.
PENDING=$(grep -c 'pending{' ch*.tex 2>/dev/null | awk -F: '{s+=$2} END {print s+0}')
PENDING=${PENDING:-0}
if [ "$PENDING" -gt 0 ]; then
  echo
  echo "  !! $PENDING pending marker(s) still in the document."
  echo "     Run: python tools/make_results.py, then write those verdicts."
fi

if [ "$BADBOX" -gt 0 ]; then
  echo
  echo "== overfull boxes over 3pt =="
  grep -E "Overfull \\\\hbox \([0-9]+\.[0-9]+pt" report.log \
    | awk -F'pt' '{print $1"pt"}' | head -20
fi

exit $STATUS
