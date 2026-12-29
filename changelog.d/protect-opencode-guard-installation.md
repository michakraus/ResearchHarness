<!-- coderabbit-ai-generated:v1 -->

- **Protect custom OpenCode installations from session writes.** The generated sandbox policies make the OpenCode configuration directory read-only. Run `harness install --apply` with the same `OPENCODE_CONFIG_DIR` used to launch `agentbox opencode`; choose a dedicated directory for OpenCode's configuration.
