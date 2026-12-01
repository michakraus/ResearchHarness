- **The `pre-push` hook runs itself on the interpreter of the Python environment when the `python3`
  of the PATH is older than 3.14.** Before, it refused every push on such a `python3`, such as the
  3.12 of Ubuntu 24.04, although `harness` itself runs there. `bin/harness` of the hook's own
  checkout names the interpreter, and the hook still refuses the push where the environment has
  none.
