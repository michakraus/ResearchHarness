<!-- coderabbit-ai-generated:v1 -->

- **Apply shell guards to commands wrapped by `time`.** GNU and macOS timing options no longer hide the command from the recursive removal check. The check asks when it cannot read the timing options and the command mentions a removal.
