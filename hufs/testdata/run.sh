#!/usr/bin/env bash
#
# Usage:
#   hufs/testdata/run.sh <function name>

set -o nounset
set -o pipefail
set -o errexit

# This is checked in, so we see it in CI
gen-small-bin() {
  head --bytes 100 < /dev/urandom \
    > hufs/testdata/small-bin.mystery
}

# DO NOT CHECK this in.
gen-large-bin() {
  head --bytes 500000 < /dev/urandom \
    > hufs/testdata/large-bin.mystery
}

# This is checked in: about 2 KB
gen-small-png() {
  hufs/testdata/gen_png.py hufs/testdata/oils.png 8
}

# DO NOT CHECK this in.  About 3 MB, bigger than MAX_IMAGE_BYTES, because the
# noise doesn't compress.
gen-large-png() {
  hufs/testdata/gen_png.py hufs/testdata/large-oils.png 60 40
}

"$@"
