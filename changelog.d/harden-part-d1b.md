- **Split `hooks/guard/path_list.py` into focused stdlib-only submodules, unify bracket scanning,
  fail closed on negated brackets, and invalidate `+=` variable appends.** Move glob tokenization,
  automata, segment/name matchers, and program glob steps into `hooks/guard/glob_match.py`, shell
  word expansion and substitution/segment scanning into `hooks/guard/word_expand.py`, and
  program-specific glob extraction and bounded walking into `hooks/guard/program_globs.py`, keeping
  `hooks/guard/path_list.py` as a facade re-exporting all existing public symbols with an acyclic
  dependency graph. Replace the five separate bracket scanners (`glob_tokens`, `segment_glob`,
  `glob_automaton`, `name_pattern`, and `repeated`) with one linear-time `bracket_end()` scanner
  (and `BracketMemo` / `bracket_closes()`) that parses leading `!`/`^` negation, literal leading
  `]`, nested POSIX bracket sub-elements (`[:...:]`, `[....]`, `[=...=]`), and `\.` escapes
  without crossing `/` when `stop_slash=True`, while keeping both escaped and literal-backslash
  bracket closings across decoded shell words, automata, and program globs and scanning
  slash-containing brackets across `/` in program patterns (`grep`, `rg`, `fd`, `find`, `tree`).
  Fail closed (matching any single name character) on all negated brackets (`[!...]`, `[^...]`),
  nested `[`, and `\` inside brackets across `bracket()`, `segment_glob()`, `bracket_pattern()`,
  and `name_pattern()`, while preserving `U+0130` multi-character (retaining every reachable end
  position in `match_runs()`) and `U+03A3` contextual lower-case folds. Match `+=` append
  assignments via `ASSIGN_APPEND` in `known_values()`, `cd_words()`, `excluded()`, and
  `command_words()` so appended variables are marked unknown (`None`), and parse `cd`, `chdir`,
  `pushd`, and `popd` options in `move_target()` through `hooks/guard/dir_track.py` so unknown
  flags fail closed (`None`).
