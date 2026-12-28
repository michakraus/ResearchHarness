<!-- coderabbit-ai-generated:v1 -->

- **Give each formatter run its own diagnostics directory.** The formatter keeps its log and retry files open so that existing paths cannot redirect writes. It prints the new log path under the configured output directory.
