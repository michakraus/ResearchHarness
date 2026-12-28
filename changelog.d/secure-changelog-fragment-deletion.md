<!-- coderabbit-ai-generated:v1 -->

- **Keep changelog rollups inside the fragment directory.** The CLI rejects a symlink in place of `changelog.d/` and reads and removes fragments through the directory it originally opened.
