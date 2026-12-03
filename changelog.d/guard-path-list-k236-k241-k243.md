- **The path list now lists what `find`, `rg`, `grep` and `fd` match themselves, gives the full
  test to a glob below a directory that it cannot place or list, bounds the textual test of a call,
  reads the files that a startup file sources and the script of a `trap` (K236, K241, K242,
  K243).** In Antigravity, oh-my-pi and OpenCode, `find <dir> -name 'serv*'`,
  `rg -g 'serv*' x <dir>`, `grep -r --include='serv*' x <dir>`, `fd serv <dir>` and `cat $D/serv*`
  passed beside a `server.key`. The pattern of `find` (`-name`, `-iname`, `-path`, `-wholename`),
  `rg` (`-g`, `--glob`, `--iglob`), `grep` (`--include`) and `fd` is now matched as that program
  matches it against the paths below its start directories, links followed and hidden names
  included, at most 50000 entries for one pattern and 200000 for all the patterns of a call, so
  that `rg x <tree> -g q0.py … -g q499.py` over 48000 files takes 0.2 s, not 15 s; a glob word's variable is resolved from a literal assignment
  earlier in the command, as in `D=hooks; ls $D/*.py`, or, for a name that the command does not
  assign, from the guard's environment, but none after a part that runs `eval`, `source` or `.`;
  and a glob whose directory holds a `$` that is left, or
  passes the cap of its listing, gets the full test.
  A directory that does not exist gives no path, so `ls src/*.jl` still passes there, and a glob of
  wildcards alone below it gets the full test, as after an earlier part that can write.
  `find . -name '*'` now passes in a directory with no denied name. The full test also refuses
  `cat $UNSET/*.py` and `find ~/Research -name '*.py'` (K245). A glob word whose glob part is
  longer than 16 KiB, or past 64 KiB of glob parts in the call, is now refused: `cat */a/a/…`
  took 1.6 s at 32 KiB and 55 s at 1 MiB, and is now refused in 0.02 s and 0.36 s, `cat [/[/…`
  took 1.6 s and 51 s and is refused in 0.01 s and 0.26 s, and the textual test reads each pair
  of character tests once, so a glob part of 16 KiB takes 0.2 s in place of 0.8 s. A `source` or
  `.` of `$BASH_ENV`, `~/.zshenv` or `$ZDOTDIR/.zshenv` is followed to a depth of four files, a
  path that the check cannot place counts as a dot option, and rustup's `. "$HOME/.cargo/env"` is
  read. The script of
  a `trap` is read as a command: `trap "cat ~/.netrc" EXIT` and `trap "cat *" EXIT; cp -r <dir>/. .`
  are refused, Antigravity's Bash rules read it too, and a `trap` whose script cannot write no
  longer counts as a part that can write. `diff -r`, `diff --recursive` and `git diff --no-index`
  now read below their paths. A variable in the glob name (K244), the other checks of the guard
  (K246), the patterns of other programs, such as `tree -P` (K247), and a glob with a literal
  character after an earlier part that can write (K248) remain open.
