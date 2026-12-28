<!-- coderabbit-ai-generated:v1 -->

- **Secure native parser loading in ast-grep.** The pre-commit hook and static gate require
  `RESEARCH_HARNESS_AST_GREP_CONFIG` to point to a trusted configuration outside the checkout.
  Keep the parser it names outside contributor control. Without a trusted configuration, the
  hook skips the scan and the gate gives no scan verdict.