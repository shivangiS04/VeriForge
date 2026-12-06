#!/usr/bin/env bash
# Reference solution (oracle): apply the generated reference patch to the untouched
# baseline. Fails if the repository is not at the approved commit or if the patch does
# not apply cleanly.
set -euo pipefail

cd /app
BASE_COMMIT="57d9ac6c2cf793217c7d7b5386281539f17d701c"
PATCH="$(dirname "$0")/reference.patch"

test "$(git rev-parse HEAD)" = "$BASE_COMMIT"
git apply --check --verbose "$PATCH"
git apply "$PATCH"
git --no-pager diff --stat
