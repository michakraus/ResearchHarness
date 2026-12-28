<!-- coderabbit-ai-generated:v1 -->

- **Keep the worktree broker responsive to authenticated requests.** Limit how long incomplete requests can stay open, and check request tokens before handing work to the serial Git worker.
