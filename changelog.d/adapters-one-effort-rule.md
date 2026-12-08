- **OpenCode writes one effort per agent, in oh-my-pi's order.** The level is the agent's
  `[variants]` entry, else its `[reasoning_effort]` entry, else its model's `[model_variants]`
  entry; OpenCode writes a level from `[reasoning_effort]` as `reasoningEffort:` and any other as
  `variant:`. Before, an agent with a `[reasoning_effort]` entry on a model with a
  `[model_variants]` entry got both keys, at two levels, and the `[variants]` entry did not win
  over `[reasoning_effort]`. Move a seat whose model has a variant for its level from
  `[reasoning_effort]` to `[variants]`.
