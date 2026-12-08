- **New rule `rules/lean-code.md`, loaded on any `.lean` file.** It points review at statements
  and definitions, which no kernel checks; requires Mathlib's definitions or a proved bridge to
  them; limits finished work to the axioms `propext`, `Classical.choice` and `Quot.sound`; asks for
  a witness that a theorem is not vacuous and a counterexample for a hypothesis the source omits;
  cites manuscripts by label, not line number; and states the `pp` options and lax whitespace that
  keep a `#guard_msgs` snapshot stable. The OpenCode and Antigravity deltas list it.
