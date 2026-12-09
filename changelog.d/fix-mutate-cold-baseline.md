- **`mutate.jl` runs the units once unmutated before a cold mutant, and gives no verdict on units
  that fail there.** A cold run read the exit status of `run-tests.jl` alone, so a unit that
  already failed on the head made every mutant of it CAUGHT, with no warning: a test-only mutant of
  a test file whose accuracy bounds waited for a change of a dependency read as caught. Only the
  warm workers had a baseline. Now the first cold run of a unit set runs it on an unmutated copy;
  when it does not pass, no mutant runs cold and each is UNKNOWN, "the units fail on the unmutated
  tree", with the log of that run, in the edit mode, `--list` and the cold runs of `--warm`, the
  smoke mutant included. `gate.jl` reads such a mutant as no verdict, as before. A passing baseline
  is kept under `~/Research/.scratch/mutants/baselines/` for the tree hash, the units and the Julia
  version, so the next run on the same tree does not repeat it; a failing one runs again.
