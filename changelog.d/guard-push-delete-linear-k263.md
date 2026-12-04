- **The push-delete check reads the refspecs of all the `git` calls of one part in one pass
  (K263).** It read the rest of the part again for each `git` call whose subcommand it cannot
  know, so `"git $x a: "` repeated to 64 KiB took 12.6 s in the check alone, past the 5 s timeout
  of the guard hook, and 1 MiB did not finish in 60 s. It now takes 0.05 s for 64 KiB, and the
  full guard takes about 1.3 s for 1 MiB.
