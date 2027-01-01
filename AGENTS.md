# AGENTS.md

(2026-12: first draft written by Claude itself)

Guidance for AI coding agents working in the Oils repo.  Humans should start
with [README.md](README.md) and [doc/repo-overview.md](doc/repo-overview.md).

Read the [AI Contribution Policy](https://github.com/oils-for-unix/oils/wiki/AI-Contribution-Policy)
before sending changes.

## Orientation

- Oils is written in **typed Python 2**, then translated to C++ by `mycpp/`.
  The "dev build" runs the Python directly: `bin/osh`, `bin/ysh`.
- Code in `osh/`, `ysh/`, `core/`, `frontend/`, `builtin/`, `data_lang/`,
  `display/` must stay in the subset mycpp can translate: Python 2 syntax,
  MyPy type comments (`# type: (int) -> str`), no dynamic tricks.
- Main directories are described in [doc/repo-overview.md](doc/repo-overview.md);
  subdirectory READMEs are linked from [README-index.md](README-index.md).

## Conventions

- **Shell scripts are task files.**  Most entry points are `dir/script.sh <function> [args]`,
  e.g. `hufs/src-tree.sh soil-run`.  Read the script to find its functions.
  `soil-run` is conventionally the function CI runs.
- **CI task list:** `soil/worker.sh` lists every CI task as
  `name  command  output-path`.  Use it to find how something is built or tested.
- **Generated / output dirs** start with `_`: `_devbuild/` and `_gen/` (generated
  code), `_bin/`, `_build/` (C++ build), `_tmp/`, `_test/` (test output),
  `_release/`.  Don't edit or commit them.
- `test/spec.sh` is GENERATED (`test/spec-runner.sh gen-task-file`); don't hand-edit.
- Commit messages are prefixed with the area: `[osh] ...`, `[builtin/umask] ...`,
  `[spec/builtin-umask] ...`, `[build] ...`, `[refactor] ...`.

## Building

    build/py.sh all            # Python dev build: generates _devbuild/, *.so, help
    build/py.sh minimal        # faster, fewer deps (slow lexer, no help builtin)

    ./NINJA-config.sh          # generate build.ninja for the C++ build
    ninja _bin/cxx-dbg/osh     # also cxx-asan, cxx-opt

Dependencies are described on the
[Contributing](https://github.com/oils-for-unix/oils/wiki/Contributing) wiki page.

## Testing

**Spec tests** (`spec/*.test.sh`) are the main tests.  They compare OSH against
bash, dash, mksh, zsh, etc.  Each `#### case` has expected `## STDOUT:` and
per-shell `## BUG` / `## N-I` / `## OK` variants.

    test/spec.sh builtin-umask             # one file, Python OSH vs other shells
    test/spec.sh builtin-umask -r 3 -v     # one case (index 3), verbose
    test/spec-cpp.sh run-file builtin-umask  # same file against C++ (_bin/cxx-asan)

Failing tests are fine to merge if `## oils_failures_allowed: N` at the top of
the file is updated.  Search for related tests with `grep <feature> spec/*.test.sh`.

**Unit tests** are `*_test.py` next to the code:

    test/unit.sh unit osh/word_parse_test.py
    test/unit.sh all

**Type checking and lint:**

    devtools/types.sh check-oils
    test/lint.sh all-py

## Making changes

- Write or update a spec test first.  A behavior change in OSH should match
  what bash (or most shells) do, or be marked as a deliberate difference.
- Make it work in Python first; then check the C++ translation with
  `ninja _bin/cxx-asan/osh` and `test/spec-cpp.sh run-file <name>`.
- Keep diffs small and focused.
- Disclose the files you write.  In a new file, put `(Written by Claude.)`, or
  your agent's name, right after the short description at the top: in the
  module docstring in Python, or the first comment in shell and C++.

## Lessons from Code Review

- [doc/code-reviews/2026-12-src-tree.md](doc/code-reviews/2026-12-src-tree.md) - avoid
  shotgun parsing, readable regexes and templates, and reuse the repo's
  infrastructure.
