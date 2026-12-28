<!-- coderabbit-ai-generated:v1 -->

- **Reject symlinks during changelog rollup.** The rollup reads regular fragments from the repository’s `changelog.d/` and refuses linked fragments or a linked fragment directory before their contents can enter the changelog.
