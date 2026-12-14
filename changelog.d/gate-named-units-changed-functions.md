- **`gate.jl` runs a named list of a file with no test mirror on the test files that name the
  function its mutants change.** It took the test files that name a name that the file alone
  defines, and a mutant that changes one method of a function with methods in several files
  changes no such name. In one package, 6 mutants of one-line methods of a tolerance default ran
  on 7 test files that name the method types, and all 6 survived; the tests that pin the defaults
  call the options function that calls the changed one, and lie in the `slow` group. In another,
  12 mutants of such methods ran on 8 large test files, and 9 reached the time limit of 600 s. Now
  a file with no mirror gets the test files, of any group, that name a function that holds a
  mutant's edit; where none does, those that name a function of `src/` or `ext/` that calls one;
  and only then the earlier rules. The detail line in `gate.md` names the rule and the functions.
  In the first package the units become the one test file that calls the options function, and
  `mutate.jl --warm` on it gives 6 of 6 CAUGHT. In the second the units become 3 test files
  instead of 8, and the run ends in 35 minutes with no UNKNOWN: the 6 mutants of the mirrored file
  are CAUGHT, and the 6 of the file with no mirror survive. The test that pins those reaches the
  changed functions only through another package's constructor and names none of them, so no rule
  by name finds it; `--units` names it.
  `mutate.jl` finds the changed functions with the same function as its smoke mutant.
  `gate-test.jl` checks a changed method of a function with methods in two files, a qualified
  method, a caller, a test in the `slow` group, and the fallback for an edit outside a function;
  each check but the fallback fails before the fix.
