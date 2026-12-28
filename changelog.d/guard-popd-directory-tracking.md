<!-- coderabbit-ai-generated:v1 -->

- **Track the working directory after `popd -n`.** The recursive removal guard now checks relative paths from the directory where the shell stays. If directory stack options make that directory uncertain, the guard asks before a relative recursive removal.
