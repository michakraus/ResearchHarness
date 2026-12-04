- **The git checks and the sandbox check read the leading assignments of a part once (K264).**
  The git checks found the command word of the part again for each `git` call whose repository
  they cannot know, and the sandbox check copied the rest of the part for each leading
  assignment, so a part of many assignments `X=1` and many `git -C $x` calls took a time
  quadratic in its size: 9.4 s for 128 KiB in each git check alone, past the 5 s timeout of the
  guard hook, and 1 MiB gave no answer in 45 s. The full guard now takes about 1 s for 1 MiB.
