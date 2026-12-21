- **`julia-callers.jl` finds a call made inside a closure** — a comprehension, a generator, a `do`
  block or an anonymous function. Such a call is in a method of the closure's type, and the module
  binding of a closure type holds the type and no instance, so the walk, which kept only values
  that are a `Function`, never scanned it: `callers` missed the caller, and `dead` reported a
  function called only inside a closure as dead. The script takes the methods of each closure type
  of the target modules from the method table by signature, and reports the call under the name of
  the outermost method that constructs the closure. The call method of a callable struct that
  subtypes `Function` is found too, under the struct's name. `julia-callers-test.jl` checks every
  kind of closure, a module-qualified method of a `Base` function, a callable struct, `dead`, and a
  local variable that shares the function's name; CI and the pre-push hook run it.
