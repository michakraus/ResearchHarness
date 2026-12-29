- **Fix definite guard hook bugs across lone surrogates, brace and parenthesis bounds, cross-case
  bracket ranges, `rm_scope` precedence, redirection targets, subcommand slicing, multi-push
  inspection, and here-strings.** `hooks/guard/frontends/claude.py` catches `UnicodeEncodeError`
  on lone UTF-16 surrogates in Bash commands and raises `HarnessError`, `hooks/guard/shell.py`
  rejects `0xD800..0xDFFF` in `code_point()`, and `hooks/guard/paths.py` catches
  `UnicodeEncodeError` across its OS lookups. `hooks/guard/path_list.py` bounds brace width before
  integer parsing in `starred()`, `group_globs()`, and `sequence()`, replaces recursion in
  `segments()` with a size-bounded explicit stack that fails closed in `ruled()`, and expands
  bracket character ranges in original code-point order before case-folding across ASCII and
  Unicode in `overlaps()`, `glob_automaton()`, and `glob_steps()` (handling non-1-to-1 `U+0130`
  and `U+03A3` folds and failing closed on negated brackets).
  `hooks/guard/rm_scope.py` records `git rm` and `git merge` `ask` verdicts into `unknown` so a
  later `rm -rf` `deny` wins. `hooks/guard/sandbox_semantics.py` skips redirection targets in
  `parts()` and slices subcommand arguments by index via `git_subcommand_at()` in
  `path_screened()` and `in_work_tree()`. `hooks/guard/git_writes.py` inspects every `push` write
  in a part in `push_refusal()` (skipping `git` tokens inside an earlier `git` call's global
  option header in `writes()` and inside an earlier push's option span in `push_refusal()`,
  checking the full tail on the first push, caching default branches per repository, and parsing
  positional arguments once per check to stay linear) and consumes `--config-env`'s argument in
  `repository_of()`. `hooks/guard/shell.py` ignores `<<<` here-strings when computing the heredoc
  scan boundary in `cut_heredocs()`.
