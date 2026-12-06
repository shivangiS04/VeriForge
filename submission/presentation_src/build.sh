#!/bin/zsh
# Rebuild the submission deck and its PDF.
#
# 1. template_with_slots.pptx is the official template ("Innodata | IDEA SUBMISSION.pptx",
#    left untouched in the repo root) with six extra copies of its own content slide
#    inserted (copies of slides 4, 5, 7, 7, 10, 10), made once with the pptx skill's
#    add_slide.py. Master, theme, logos, backgrounds and embedded fonts are the template's.
# 2. build_deck.py fills all 17 slides and writes ../VeriForge_Innodata_2026_Submission.pptx.
# 3. export_pdf.sh exports that PPTX to PDF with Microsoft PowerPoint itself (AppleScript),
#    so the PDF is rendered from the final deck, not recreated.
#
# assets/ holds crops of a screenshot of the running dashboard (/harbor) for run
# harbor_20261206T154213Z_57d9ac6c, captured with headless Chrome.
set -euo pipefail
HERE=${0:A:h}
python3 "$HERE/build_deck.py"
"$HERE/export_pdf.sh" "$HERE/../VeriForge_Innodata_2026_Submission.pptx" \
                      "$HERE/../VeriForge_Innodata_2026_Submission.pdf"
echo "built $HERE/../VeriForge_Innodata_2026_Submission.{pptx,pdf}"
