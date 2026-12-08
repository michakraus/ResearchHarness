- **OpenCode's default model is `gwdg/deepseek-v4.1-flash-1017`, DeepSeek v4.1 Flash on GWDG SAIA,
  in place of `opencode-go/deepseek-v4.1-flash`.** The installation has no OpenCode Go plan any
  more, so a session or a dispatcher on the old default could not start. The `gwdg` provider is
  not built into OpenCode: it comes from the user's `providers.toml`, which `harness install`
  renders into `opencode.jsonc`. An installation without that provider changes the `model` line
  of `adapters/opencode/opencode.jsonc`.
