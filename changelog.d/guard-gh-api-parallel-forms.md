- **The `gh api` check reads more forms of `parallel`.** A DELETE passed behind a cluster of options such
  as `-kj 8`, behind options such as `--slf hosts`, and with several `:::` lists, as in
  `parallel gh api {2} repos/<owner>/<repo>/{1} ::: a ::: -XDELETE`. Each is refused. The check of a long
  `parallel` command with many replacement strings also takes less time: it stops after about 250,000
  characters, which all `parallel` commands of a call share, and a call with more than that asks when it
  holds `gh` or `glab`.
