- **`harness test docs` runs the docs workflow's build and check.** A line of `adapters.md` that
  started with `<hook>` inside a code span, and a first use of "worktree" on `setup-reference.md`
  with no link to the glossary, passed every Markdown check of `harness test`, and the docs
  workflow failed on `main`: the Vue compiler of VitePress reads the line as an open tag, and
  `docs:check` requires the link. Both are fixed, and the docs part now runs `npm run docs:build`
  and `npm run docs:check` and fails with their message. Where npm or `docs/node_modules/` is
  missing, the case prints a `skip` line that names `npm ci --prefix docs`.
