# Third-party notices

VeriForge's own code is under the MIT License (see [LICENSE](LICENSE)). The material below is not, and keeps its own terms.

## Click (pallets/click), BSD-3-Clause

The five Harbor task packages in `datasets/veriforge/` and the evidence in `runs/harbor/` contain material derived from Click 8.5.1 (commit `57d9ac6c2cf793217c7d7b5386281539f17d701c`):

- the reference patches (`solution/reference.patch`), which modify Click's source;
- test files that use Click's API;
- lists of Click's upstream test IDs;
- logs of Click's test suite.

Click itself is not vendored. The task images fetch it from GitHub at the pinned commit.

```
Copyright 2014 Pallets

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are
met:

1.  Redistributions of source code must retain the above copyright
    notice, this list of conditions and the following disclaimer.

2.  Redistributions in binary form must reproduce the above copyright
    notice, this list of conditions and the following disclaimer in the
    documentation and/or other materials provided with the distribution.

3.  Neither the name of the copyright holder nor the names of its
    contributors may be used to endorse or promote products derived from
    this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS
"AS IS" AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT
LIMITED TO, THE IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A
PARTICULAR PURPOSE ARE DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT
HOLDER OR CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL,
SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING, BUT NOT LIMITED
TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES; LOSS OF USE, DATA, OR
PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON ANY THEORY OF
LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT (INCLUDING
NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
```

## Fonts, SIL Open Font License 1.1

`submission/video_assets/fonts/` holds two fonts. Each licence text sits beside its font file.

| Font | Copyright | Licence file |
|---|---|---|
| League Spartan | 2020 The League Spartan Project Authors | `OFL-LeagueSpartan.txt` |
| Roboto | 2011 The Roboto Project Authors | `OFL-Roboto.txt` |

## Innodata AI Hackathon template images

The following come from the official Innodata AI Hackathon 2026 presentation template and are used only for this hackathon submission. They include the Innodata and H2S logos and stock photography, and belong to their respective owners. They are **not** covered by this repository's licence.

- `submission/video_assets/brand/*.png`
- `submission/presentation_src/template_with_slots.pptx`
- `Innodata | IDEA SUBMISSION.pptx`
- `submission/VeriForge_Innodata_2026_Submission.pptx` and `.pdf`, which use the template's imagery
