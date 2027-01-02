- **Allow Antigravity's `define_subagent`, `ask_question`, `list_resources`, and `read_resource` inside `~/Research` in the guard.**
  `hooks/guard/frontends/antigravity.py` adds `define_subagent` to `AGENT_TOOLS`, `ask_question` to
  `UI_TOOLS`, and `list_resources` to `MCP_META_TOOLS` so passing calls answer `allow`, adds
  `ScriptPath` to `PATH_KEYS` so `run_workflow` script paths meet `path_list`, and allows
  `read_resource` only when its `Uri` is a local `file://` URI resolving at or below `~/Research`
  while keeping `read_resource` elsewhere, non-file URIs, `run_workflow`, `swarm`,
  `list_plugin_accounts`, and `search_marketplace` at `ask` and still denying paths on the path
  list.
