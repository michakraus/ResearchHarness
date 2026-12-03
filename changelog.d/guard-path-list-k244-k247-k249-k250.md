- **The path list now gives the full test to a variable in a glob name, reads the patterns of
  `tree -P` and `find -regex`, follows a `HOME` that the command sets, and resolves no variable in
  a loop or a function with an opaque part (K244, K247, K249, K250).** In Antigravity, oh-my-pi and
  OpenCode, `cat serv*$x`, `tree -P 'serv*' <dir>`, `find <dir> -regex '.*serv.*'`,
  `HOME=<dir>; cat ~/serv*` and `for i in 1 2; do rg -g 'serv*' x $D; eval "$X"; done` passed
  beside a `server.key`. A `$NAME` in a glob part now gets the full test, unless it stands only
  inside single quotes in a command with no other quoting, as in
  `sed -n '/\[compat\]/,$p' Project.toml`, which still passes. Each
  alternative of a `tree -P` is matched against the names below its directories, and a `-regex`
  or `-iregex` of `find` as a pattern that matches every path. In a command that can set `HOME`,
  by an assignment, `read` or `export` of `HOME`, or by a part that can set a variable that the
  check does not read, such as `eval`, `source` or `.`, a leading `~` or `$HOME` of a glob
  takes the value that the command assigns, else the full test, and a `cd` to the home is a move
  that the check cannot place; after such a move, a glob with a literal character keeps the
  anchored test, as after `cd "$X"` (K248, K249). In a command with an opaque part and a loop or a
  function, no variable is resolved in any part.
