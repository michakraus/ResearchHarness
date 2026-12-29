<!-- coderabbit-ai-generated:v1 -->

- **Bound workflow matrix expansion in `harness ci-protection`.** The command rejects matrices that exceed GitHub's 256 row limit or exhaust the work budget shared by a repository's extra workflows. It reports the workflow and job instead of exhausting local resources.
