- **A review or comment write through `gh api` asks when it holds an unquoted expansion.** The shell can
  turn `{-X,DELETE}` or `$X` into a method that the check does not see, so
  `gh api repos/<owner>/<repo>/pulls/3/comments -f body=x {-X,DELETE}` passed as a comment. The rule
  covers each write that passes in an own organisation as a review, a comment, a new issue or pull
  request, a branch update or a force-cancel. Quote the value, as in `-f body="$B"`, or pass
  `-F body=@<path>`; a quoted body can hold any character. In any other `gh api` or `glab api` call,
  only a word that starts with an unquoted brace list asks.
- **The `gh api` check reads a call that `find -exec` or `parallel` runs.**
  `find . -exec gh api -X PATCH repos/<owner>/<repo>/pulls/3 -f state=closed {} +` passed without a
  prompt, and so did a DELETE. The PATCH asks, and the DELETE is refused.
- **The `gh api` check reads the flags after a backtick in a body.** It ended a call at the first
  backtick, also in quotes, so ``-f body='a `b` c' -X DELETE`` passed as a comment. It is refused.
  A GraphQL review reply whose quoted text holds a backtick asked, and passes.
