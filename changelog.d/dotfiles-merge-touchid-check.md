- **`dotfiles-merge` checks Touch ID availability before merging when `sk_provider` is
  `/usr/lib/ssh-keychain.dylib`.** On macOS, `/usr/lib/ssh-keychain.dylib` ignores a `NULL` return
  from `SecKeyCreateSignature` and writes an empty `(r=0, s=0)` signature with exit status `0`
  when Touch ID is unavailable (such as in closed clamshell mode) or cancelled. `dotfiles-merge`
  now queries `LocalAuthentication` before fetching or reviewing and stops with the refusal reason
  when Touch ID is unavailable; if `dotfiles_check` still rejects a merge signed through
  `/usr/lib/ssh-keychain.dylib`, it explains the silent empty-signature cause.
