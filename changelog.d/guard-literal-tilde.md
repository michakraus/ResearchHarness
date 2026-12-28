<!-- coderabbit-ai-generated:v1 -->

- **The shell path guard checks literal tilde directories in the working directory.** A quoted
  or escaped tilde in an assignment stays literal when the variable is used in a glob, so the
  guard checks the same directory as the shell.
