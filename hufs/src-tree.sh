#!/usr/bin/env bash
#
# Source code -> HTML tree
#
# Usage:
#   hufs/src-tree.sh <function name>

set -o nounset
set -o pipefail
set -o errexit

REPO_ROOT=$(cd $(dirname $0)/.. && pwd)  # tsv-lib.sh uses this
readonly REPO_ROOT

source build/common.sh  # log
source build/dev-shell.sh  # python2

src-tree-py() {
  # Absolute paths, since highlight-other-tree runs this in another repo
  PYTHONPATH="$REPO_ROOT:$REPO_ROOT/vendor/" $REPO_ROOT/hufs/src_tree.py "$@"
}

plan-py() {
  PYTHONPATH="$REPO_ROOT:$REPO_ROOT/vendor/" $REPO_ROOT/hufs/plan.py "$@"
}

install-deps() {
  sudo apt-get install moreutils  # for isutf8
}

lexer-files() {
  ### linked from doc/release-quality.md

  for rel_path in \
    _gen/_tmp/match.re2c-input.h \
    _gen/frontend/match.re2c.h \
    _gen/frontend/id_kind.asdl_c.h; do
    echo $rel_path
  done
}

_print-files() {
  #lexer-files

  find _gen/ -type f

  # TODO: move _devbuild/bin/time-helper elsewhere?
  find _devbuild/ -type f -a -name '*.py'
  find _devbuild/help -type f

  # For some reason it shows py-yajl
  # Remove binary file (probably should delete it altogether, but it's a nice
  # test of UTF-8)

  # TODO: ysh needs micro-syntax support
  git ls-files | egrep -v 'Python-2.7.13|^py-yajl|rsa_travis.enc' 

  return

  # We also had this way of categorizing.  Should unify these line counts with
  # micro-syntax.
  metrics/source-code.sh overview-list
}

# overview-list has dupes
sorted-files() {
  _print-files | sort | uniq 
}

readonly BASE_DIR=_tmp/src-tree

readonly BATCH_SIZE=500  # files in each chunk of a work list

_chunk-task() {
  ### Write the pages for the paths in one chunk.  stdout: rows of counts.tsv
  local task=$1
  local chunk=$2
  local work_dir=$3
  local out_dir=$4
  shift 4  # Remaining args are flags for src_tree.py

  case $task in
    image)
      # micro_syntax doesn't read images
      src-tree-py write-image-pages "$out_dir" "$@" < $chunk
      ;;
    micro-syntax-*)
      local lang=${task#micro-syntax-}
      xargs -d $'\n' --no-run-if-empty -- \
        $REPO_ROOT/_tmp/micro-syntax/micro_syntax -l $lang -w < $chunk \
        | src-tree-py write-file-pages $work_dir/plan.tsv "$out_dir" "$@"
      ;;
    *)
      die "Invalid task $task"
      ;;
  esac
}

_run-chunk() {
  ### Run one chunk of a work list; xargs -P runs many at once
  #
  # Each chunk writes its own counts and log, so the output of parallel
  # processes doesn't interleave.  It prints one line when it's done.

  local chunk=$1  # e.g. chunks/micro-syntax-py.0003.txt
  local work_dir=$2
  local repo_dir=$3
  local out_dir=$4
  shift 4  # Remaining args are flags for src_tree.py

  local name
  name=$(basename $chunk .txt)  # micro-syntax-py.0003
  local task=${name%.*}  # micro-syntax-py

  local counts=$work_dir/counts/$name.tsv
  local log=$work_dir/logs/$name.log

  # micro_syntax and src_tree.py read paths relative to the repo
  cd "$repo_dir"

  # A subshell, so we print the line below even if it calls die
  if ( _chunk-task $task $chunk $work_dir "$out_dir" "$@" ) \
    > $counts 2> $log; then
    echo "$name: $(wc -l < $chunk) files, log in $log" >&2
  else
    echo "$name: FAILED, see $log" >&2
    return 1
  fi
}

all-html-to-files() {
  ### Plan, then write the page of each file, in parallel
  local out_dir=$1  # absolute paths, since the chunks run in the repo
  local work_dir=$2  # has manifest.txt
  local repo_dir=$3
  shift 3
  # Remaining args are flags for src_tree.py, like --root-name
  #
  # Writes $work_dir/plan.tsv and $work_dir/counts.tsv

  rm -r -f $work_dir/{work,chunks,counts,logs}
  mkdir -p $work_dir/{work,chunks,counts,logs}

  # plan.tsv has the action for each file, so every page can be written with
  # the whole tree.  work/TASK.txt has the paths for each task.
  ( cd "$repo_dir" && plan-py $work_dir < $work_dir/manifest.txt )

  # Split each work list into chunks, to run in parallel
  local work task
  for work in $work_dir/work/*.txt; do
    task=$(basename $work .txt)
    split --lines $BATCH_SIZE --numeric-suffixes --suffix-length 4 \
      --additional-suffix .txt $work $work_dir/chunks/$task.
  done

  local -a chunks=( $work_dir/chunks/*.txt )
  local num_jobs=${NUM_JOBS:-$(nproc)}
  log "=== ${#chunks[@]} chunks, $num_jobs at a time ==="

  printf '%s\n' "${chunks[@]}" \
    | xargs -d $'\n' -P $num_jobs -I {} -- \
      $REPO_ROOT/hufs/src-tree.sh \
        _run-chunk {} $work_dir "$repo_dir" "$out_dir" "$@"

  # The chunks in a fixed order, so counts.tsv is the same every time
  { src-tree-py print-counts-header
    cat $work_dir/counts/*.tsv
  } > $work_dir/counts.tsv
}

check-is-utf8() {
  local manifest=$1

  log '--- Checking that files are UTF-8'
  log ''

  if ! xargs isutf8 --list < $manifest; then
    echo
    die "The files shown aren't UTF-8"
  fi
}

highlight-oils() {
  local variant=opt
  #local variant=asan

  hufs/micro-syntax.sh build $variant
  echo

  local www_dir=_tmp/src-tree-www
  mkdir -p $BASE_DIR $www_dir

  sorted-files > $BASE_DIR/manifest.txt
  wc -l $BASE_DIR/manifest.txt
  echo

  # Fails if there is non UTF-8
  # Disable until moreutils is in our Soil CI images
  # check-is-utf8 $BASE_DIR/manifest.txt

  time all-html-to-files $REPO_ROOT/$www_dir $REPO_ROOT/$BASE_DIR $REPO_ROOT

  # Now write index.html dir listings
  log "Writing dir pages to $www_dir"
  time src-tree-py write-dir-pages $BASE_DIR/plan.tsv $BASE_DIR/counts.tsv \
    $www_dir
}

soil-run() {
  ### Write tree starting at _tmp/src-tree/index.html

  highlight-oils
}

copy-web-files() {
  ### Copy the CSS and JS that the tree's pages use, in the layout of web/

  local web_dir=$1

  mkdir -p "$web_dir/table"
  cp -v \
    web/base.css web/src-tree.css web/src-tree-md.css \
    web/ajax.js web/src-tree.js \
    "$web_dir"

  cp -v web/table/table-sort.js "$web_dir/table"
}

publish-oils() {
  ### Copy the tree from highlight-oils to a dir, in the same layout as a release
  #
  # Example:
  #   hufs/src-tree.sh highlight-oils
  #   hufs/src-tree.sh publish-oils  # to ~/www/private/oils
  #
  # Pages link to CSS in ../../web, relative to the root of the tree, so the
  # tree goes in pub/src-tree.wwz, and the CSS in web/

  local dest_dir_name=${1:-oils}
  local dest_dir=$HOME/www/private/$dest_dir_name

  local tree=$dest_dir/pub/src-tree.wwz
  mkdir -p $tree

  cp -r _tmp/src-tree-www/. $tree/
  copy-web-files $dest_dir/web

  echo "Wrote $dest_dir"
}

# doesn't have to be a git repo
tree-manifest() {
  local dir=$1

  # Dirs are pruned, so find doesn't walk them.  Files are filtered below.
  local -a query=(
       -name '.git' -a -prune
    -o -name '__pycache__' -a -prune

    # don't count oils.DEPS
    -o -name '*.DEPS' -a -prune

    # big Oils dirs.  We DO want dirs like _devbuild and _gen, since we can
    # look at the source.
    -o -name '_build' -a -prune
    -o -name '_cache' -a -prune
    -o -name '_release' -a -prune
    -o -name '_tmp' -a -prune
    -o -name 'Python-2.7.*' -a -prune

    # print relative path
    -o -type f -a -printf '%P\n'
  )

  # Filter files by extension:
  # .age - encrypted secrets
  # .pyc -  Python bytecode.
  find $dir "${query[@]}" | egrep -v '\.(age|pyc)$'
}

highlight-other-tree() {
  ### Write an HTML tree for any git repo, as a plain dir with its own CSS
  #
  # Example:
  #   hufs/src-tree.sh highlight-other-tree ~/scratch/shxa-admin ~/www/private/shxa-admin

  local repo_dir=$1
  local out_dir=$2
  local root_name=${3:-$(basename "$repo_dir")}

  repo_dir=$(cd "$repo_dir" && pwd)  # absolute, since the chunks cd to it

  hufs/micro-syntax.sh build opt
  echo

  mkdir -p "$out_dir"
  out_dir=$(cd "$out_dir" && pwd)  # absolute, since we cd to the repo

  copy-web-files "$out_dir/_web"

  local work_dir=$REPO_ROOT/_tmp/src-tree-other/$(basename "$repo_dir")
  mkdir -p "$work_dir"

  # *.age files are encrypted secrets; don't publish them
  tree-manifest $repo_dir > $work_dir/manifest.txt
  wc -l $work_dir/manifest.txt
  echo

  local -a flags=(
    --web-prefix _web --root-name "$root_name" --git-url ''
    --nav-url .. --nav-anchor Up
    --convert-pipe-tables
  )

  all-html-to-files "$out_dir" $work_dir "$repo_dir" "${flags[@]}"

  # src_tree.py reads READMEs relative to the repo
  pushd "$repo_dir" > /dev/null
  src-tree-py write-dir-pages $work_dir/plan.tsv $work_dir/counts.tsv \
    "$out_dir" "${flags[@]}"
  popd > /dev/null

  echo "Wrote $out_dir"
}

highlight-oilshell-deploy() {
  ### A tree with PNG and JPG files, for testing.  Faster than highlight-pigloo
  #
  # The same tree is in ~/www/private/oils-for-unix/, but this one is at the
  # top level.

  highlight-other-tree ~/scratch/oils-for-unix/oilshell.org__deploy \
    ~/www/private/oilshell.org__deploy
}

highlight-oils-fs() {
  ### Highlight oils from the file system, as a test

  # highlight-oils uses git ls-files, via _print-files

  highlight-other-tree ~/scratch/oils-for-unix/oils \
    ~/www/private/oils-fs
}

highlight-pigloo() {
  time for root in shxa-admin oils-for-unix pigloo-deps; do
    time highlight-other-tree ~/scratch/$root ~/www/private/$root
    echo ======
  done
}

cat-benchmark() {
  # 355 ms to cat the files!  It takes 2.75 seconds to syntax highlight 'src_tree.py files'
  #
  # Producing 5.9 MB of text.
  time sorted-files | xargs cat | wc --bytes

  # Note: wc -l is not much slower.
}

micro-bench() {
  # ~435 ms, not bad.  cat is ~355 ms, so that's only 70 ms more.

  local variant=opt
  #local variant=asan
  hufs/micro-syntax.sh build $variant

  local lang=cpp

  # Buggy!
  local lang=py

  # optimization:
  # lang=cpp: 11.4 MB -> 11.3 MB
  time sorted-files | xargs _tmp/micro-syntax/micro_syntax -l $lang | wc --bytes

  # optimization:
  # lang=cpp: 18.5 MB -> 18.4 MB
  time sorted-files | xargs _tmp/micro-syntax/micro_syntax -l $lang -w | wc --bytes
}


#
# Misc ways of counting files
# TODO: unify or remove these
#

repo() {
  git ls-files
}

no-cpython() {
  grep -v 'Python-2.7.13'
}

compress() {
  local out=_tmp/source-code.zip

  rm -f -v $out

  repo | no-cpython | xargs --verbose -- zip $out
  echo

  # 1688 files in 3.6 MB, OK seems fine
  repo | no-cpython | wc -l

  ls -l -h $out
}

extensions() {
  repo \
    | no-cpython \
    | grep -v 'testdata/' \
    | awk --field-separator . '{ print $(NF) }' \
    | sort | uniq -c | sort -n
}

#
# Debug CSS
#

css-deploy() {
  local host=oilshell.org
  ssh $host mkdir -p $host/tmp
  scp web/src-tree.css $host:$host/tmp
  sed 's;../../../web/;;g' _tmp/src-tree/www/configure.html > _tmp/configure.html
  scp _tmp/configure.html $host:$host/tmp
}

if test $(basename $0) = 'src-tree.sh'; then
  "$@"
fi
