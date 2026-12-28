<!-- coderabbit-ai-generated:v1 -->

- **Reject redirected Git metadata in linked worktrees.** The sweep and removal hook keep worktrees whose admin path or backlinks use symlinks, so Git cannot read a different repository's configuration through those links.
