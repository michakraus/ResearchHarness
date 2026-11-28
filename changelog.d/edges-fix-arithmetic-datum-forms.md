- **`skills/build-part/edges.md` lists two classes that CodeRabbit found after the pull request
  opened, under *A numerical method*.** The arithmetic that a fix adds reaches extreme ranges that
  the closed reproducer does not, and a verify critic that judges the fix against that reproducer
  passes it; CodeRabbit found a defect in the fix commit itself on ten pull requests in one week.
  A datum that a method accepts in several forms (a value, a callable, an in-place map) gave wrong
  results with SUCCESS in combinations that no testset ran.
