<!-- coderabbit-ai-generated:v1 -->

- **Changelog rollups safely update regular files.** The changelog command rejects symbolic links and other nonregular outputs, and replaces the changelog atomically before deleting fragments.
