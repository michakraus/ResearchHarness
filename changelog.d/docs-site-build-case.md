- **`harness test docs` builds the site with VitePress.** A line of `adapters.md` that started
  with `<hook>` inside a code span passed every Markdown check of `harness test`, and the docs
  workflow failed on `main` because the Vue compiler of VitePress reads it as an open tag; the
  line is joined, and the docs part now runs `vitepress build` into a temporary directory and
  fails with the compiler's message. Where `docs/node_modules/` is missing, the case prints a
  `skip` line that names `npm ci --prefix docs`.
