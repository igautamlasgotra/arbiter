#!/usr/bin/env bash
# Finish the two parts of the sweep the daily quota cut short: condition C
# (RQ3's false-accept rate) and the two interior points of the tau ablation.
#
#     bash tools/finish_sweep.sh
#
# DO NOT RUN THIS WHILE A DEMO MATTERS. The free tier's limit is
# GenerateRequestsPerDayPerProjectPerModel-FreeTier: 500 requests per day, per
# Google Cloud *project*, per model -- not per key. Two keys cut from the same
# project share one 500. This sweep needs roughly 600-900 requests, so if
# ARBITER_DEMO_KEY and ARBITER_GEMINI_KEYS belong to the same project, running
# this spends the demo's entire daily allowance and the live demo dies.
#
# Check first, in Google AI Studio: open each key and read the project it
# belongs to. Run this only if they differ, or only after the demo is over.
#
# Output goes to a COPY of the trace, so the committed trace -- and therefore
# every number in the submitted report -- is left exactly as it was.
set -u

ROOT="C:/Users/Gautam Lasgotra/Music/Project"
cd "$ROOT" || exit 1

SRC="traces/arbiter60.jsonl"
OUT="traces/arbiter60.extended.jsonl"

if [ ! -f "$OUT" ]; then
  echo "seeding $OUT from $SRC (so A, B, D, E and A+ are not re-run)"
  cp "$SRC" "$OUT" || exit 1
fi

echo
echo "what remains:"
python tools/run_sweep.py --out "$OUT" --phases C "E@0.70" "E@0.20" --dry-run
echo
read -r -p "run it? the demo's quota may be at stake [y/N] " reply
case "$reply" in
  [yY]*) ;;
  *) echo "nothing run."; exit 0 ;;
esac

python tools/run_sweep.py --out "$OUT" --phases C "E@0.70" "E@0.20"

cat <<'NOTE'

Done, as far as quota allowed. The submitted report is untouched: these rows
are in traces/arbiter60.extended.jsonl, not traces/arbiter60.jsonl.

To fold them into the report AFTER the viva:

    cp traces/arbiter60.extended.jsonl traces/arbiter60.jsonl
    bash tools/build_all.sh

That regenerates summary.json, every table and figure, both PDFs, both Word
files and the deck. Then rewrite three things by hand, because they are
verdicts and not numbers:

  * Section 6.6 (RQ3) currently says the false-accept rate was not obtained.
    With condition C complete it can be reported.
  * Section 6.7 (RQ4) says the tau ablation did not run and that the curve
    between the endpoints is unmeasured.
  * The literature review's "Status of the evidence" says the same two things.

Everything else in both documents quotes generated macros and updates itself.
NOTE
