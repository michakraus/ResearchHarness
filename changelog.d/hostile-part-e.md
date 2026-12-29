- **Add `scripts/hostile.jl` and `scripts/hostile-test.jl` to run base and head side by side on
  hostile numeric inputs.** The runner evaluates a case file in isolated base and head test
  environments across `Float32`, `Float64`, `BigFloat`, `Int`, and `ForwardDiff.Dual` (when
  `ForwardDiff` is loadable in the test environment) and across each case's scale range endpoints
  and `1.0` when inside that range. It fails on non-finite results from finite inputs, wrong
  numeric element types (exempting `Bool` and `AbstractArray{Bool}`), or errors on head where base
  returned a value, and reports other base-head differences beyond `8 * eps(real(T))` as `INFO:`
  for review.
