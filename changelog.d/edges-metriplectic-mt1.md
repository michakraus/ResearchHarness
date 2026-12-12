- **`skills/build-part/edges.md` adds two edge classes from part MT1 of a metriplectic MHD plan.**
  One covers a power-of-two `ldexp` rescaling of an input that carries a dual-number tangent, which
  overflows the dual intermediates near `floatmin`. The other covers a no-mutation test that
  snapshots an uninitialised output buffer, whose `NaN` bit patterns make `NaN == NaN` fail
  intermittently.
