- **OpenCode's `model` and `small_model` come from `models.toml`: the `medium` and the `small`
  model, with `[opencode.models]` over `[models]`.** Before, both were fixed in
  `adapters/opencode/opencode.jsonc` (`opencode-go/deepseek-v4.1-flash` and a local MLX model),
  so an installation without those providers had to edit a file of the repository. oh-my-pi
  already takes its default model from the `medium` tier; both frontends now follow one rule. A
  `models.toml` that maps no `medium` or no `small` model stops `harness install` with exit
  status 2.
