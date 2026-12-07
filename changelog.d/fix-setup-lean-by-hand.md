- **`harness setup` and the setup docs state the Lean 4 steps the user does by hand.** When the
  `lean` component is chosen and `lean_project` is unset or lacks a `lakefile.toml` or
  `lakefile.lean`, `harness setup` emits a *By hand* line naming project creation or cloning,
  `lake exe cache get && lake build`, `lean_project`, and `harness install --apply`.
  `docs/src/setup-reference.md` adds a `Lean and its tools` section (covering `elan`, `lean-cli`
  conflict removal on macOS, `lean-lsp-mcp`, and manual Lake project initialization), and
  `docs/src/setup-macos.md` and `docs/src/setup-linux.md` document the manual Lean steps under
  *By hand*.
