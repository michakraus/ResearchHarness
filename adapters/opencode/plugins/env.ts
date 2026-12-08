// Environment variables for shell commands — the OpenCode equivalent of Claude Code's
// `env` block in ~/.claude/settings.json.
//
// OpenCode has NO `env` key in its configuration. The shell's `create.before` plugin hook is the
// only place to set a variable that every shell command should see, so the settings that
// matter here live in this file. The hook gets one mutable event `{command, cwd, timeout,
// shell, env}`, with `env` a copy of the process environment, and the spawn uses `event.env`.
//
// THE VARIABLES are the `env` of settings/settings.proposal.json, less each `CLAUDE_CODE_*`
// variable, which configures Claude Code's own model call. `harness install` writes them into the
// empty object of ENV below in the installed copy (render_plugin of adapters/opencode/adapter.py),
// the list that oh-my-pi's `.env` must hold too; this source holds none, so it cannot drift from
// the template.
//
// THE PLUGIN API is OpenCode v2's: a default export `{id, setup(ctx)}`. JAVASCRIPT SYNTAX ONLY:
// hooks/probe.py loads a rendered copy of this file as a module under `node`.

const ENV = {};

export default {
  id: 'research-harness.env',
  async setup(ctx) {
    await ctx.shell.hook('create.before', async (event) => {
      Object.assign(event.env, ENV);
    });
  },
};
