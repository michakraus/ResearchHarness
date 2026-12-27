- **The `gh api` check reads a word of one-letter flags as `gh` does.** `gh api -iX DELETE …` is
  refused, and `gh api -iX PUT …/merge`, `-iXPUT` and `-iq <filter> -X POST …` ask, as the same call
  with separate flags does. Before, the check skipped such a word, so a delete or a merge ran with no
  question. The same holds for `glab api -iX DELETE`. A word with a one-letter flag that the check
  does not know asks. An endpoint that holds a newline no longer counts as a review, a comment or
  another write that passes, so it asks too.
