- **Quote model and effort values in OpenCode agent frontmatter.** `adapters/opencode/adapter.py`
  now serializes `model`, `variant`, and `reasoningEffort` values with single-line double-quoted
  YAML strings via `yaml.safe_dump`, preventing multiline or YAML-syntax values in model tables
  from injecting extra frontmatter keys.
