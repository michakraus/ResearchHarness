- **On Linux, `agentbox` exports each provider key file as a variable, and srt masks it.**
  `harness install` writes a key list `~/.config/research-harness/sandbox/<frontend>.keys` for
  each chosen frontend, one line `AGENTBOX_KEY_<NAME> <path>` per `{file:}` key of its providers,
  and `agentbox` exports the first line of each listed file in its variable, refusing a path that
  is no regular file, an empty line, white space, a control character and a NUL byte with one
  line on stderr that holds no key. Each frontend's srt file masks these variables and those of
  its `{env:}` keys after the forge tokens, for the hosts of the key's `https://` providers that
  `allowedDomains` covers, else of mode `deny`, and terminates TLS at those hosts. The frontends
  still read their key files, so no provider changes yet. The key list is a snapshot of the
  install: a key file named later reaches no box until the next install. `providers.toml` now
  refuses a `{file:}` path that starts with neither `~/` nor `/` or holds a `..` segment, two
  key files of one frontend whose names give one variable, and an `{env:}` key whose variable
  starts with `AGENTBOX_` or is a forge variable. On macOS the files and the launcher are
  unchanged.
