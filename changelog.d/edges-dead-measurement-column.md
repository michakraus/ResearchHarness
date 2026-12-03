- **`edges.md` names a measurement column that reads a field the code under test never fills.**
  A builder runs each column on a case where the value is known to be nonzero before it goes into
  a table, so a column that reads zero everywhere cannot carry a finding.
