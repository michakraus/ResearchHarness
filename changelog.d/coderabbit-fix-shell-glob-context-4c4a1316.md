<!-- coderabbit-ai-generated:v1 -->

- **The shell path guard accounts for ANSI-C quoting when checking glob context.** It checks
  relative globs in the directories selected by decoded shell commands and includes hidden names
  when decoded shell options enable them.
