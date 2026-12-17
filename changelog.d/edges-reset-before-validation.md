- **`skills/build-part/edges.md` lists a call that clears state and then validates a later
  argument.** A review found a run that reset its carried caches before the step's constructor
  rejected a forwarded keyword, so a caller that caught the error and continued the run started
  from cleared state. The edge asks for every check before the first write, and a refused call
  followed by a continuation compared with one run.
