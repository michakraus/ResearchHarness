#!/usr/bin/env julia
#
# Who calls this function, answered from the running system rather than from a text search.
#
# It checks one claim: a live Julia session answers the caller question exactly, including
# through module-qualified method definitions — the idiom a static index of this tree cannot see
# at all.
#
# It works by enumerating every method whose *defining* module is one of the targets, then
# scanning each method's lowered IR for a `GlobalRef` to the function. The defining module of a
# method is not where its generic lives: `Base.length(p::Problem) = nsamples(p)`, written in
# module `Example`, is a method of `Base.length` whose `m.module` is `Example`. Enumerating
# `names(M)` alone therefore misses it, which is the same class of miss that the static graph
# makes for a different reason.
#
# A call inside a closure — a comprehension, a generator, a `do` block, an anonymous function —
# is in a method of the closure's type, not of the function that writes it. The module binding of
# a closure type holds the type and no instance, so the script takes that type's methods from the
# method table by signature, and reports the call under the name of the outermost method that
# constructs the closure.
#
# Usage, inside a session that has already loaded the packages of interest:
#
#     include(".../julia-callers.jl")
#     callers(ExampleBase.nsamples, [Example, Other])
#     dead(Example.compute_difference, [Example])
#
# What it cannot do, and these are not incidental:
#   * it sees only what is **loaded**. A package that does not load is invisible, and one
#     session sees only its own dependency cone.
#   * it sees the **manifest-resolved** copy in `~/.julia/packages/`, not the working tree. Line
#     numbers and even method sets can differ from the code you are about to edit.
#   * test files and unloaded package extensions are not part of the running system, so their
#     call sites do not appear. Neither does a file that is `include`d nowhere — which is a
#     feature: for a file whose `include` is commented out, both grep and the static graph report
#     its call sites as live.
#
# So a `dead` verdict from this script means "nothing loaded calls it", never "nothing calls it".
# For the second claim, sweep the text of every repository as well.

"""
    is_closure_type(v, targets) -> Bool

Whether `v` is a function type defined in one of `targets`: the type of a closure, whose module
binding holds the type and no instance, or, harmlessly, the type of an ordinary function.
"""
function is_closure_type(v, targets)
    v isa Type || return false
    T = Base.unwrap_unionall(v)
    return T isa DataType && T <: Function && parentmodule(T) in targets
end

"""
    selftype(m::Method) -> Union{Core.TypeName, Nothing}

The type name of the function that `m` is a method of, read from its signature.
"""
function selftype(m::Method)
    sig = Base.unwrap_unionall(m.sig)
    sig isa DataType || return nothing
    F = Base.unwrap_unionall(sig.parameters[1])
    return F isa DataType ? F.name : nothing
end

"""
    methods_defined_in(targets) -> Vector{Method}

Every method whose defining module is one of `targets`, found by walking the module tree from
`Main` and taking the method tables of every function reachable from it, and the methods of every
closure type that the targets define.
"""
function methods_defined_in(targets)
    seen = Set{Method}()
    out = Method[]
    stack = Module[Main]
    visited = Set{Module}()
    while !isempty(stack)
        M = pop!(stack)
        M in visited && continue
        push!(visited, M)
        for nm in names(M; all = true, imported = true)
            isdefined(M, nm) || continue
            v = try
                getfield(M, nm)
            catch
                continue
            end
            v isa Module && push!(stack, v)
            ms = if v isa Function
                methods(v)
            elseif is_closure_type(v, targets)
                world = Base.get_world_counter()
                [x.method for x in Base._methods_by_ftype(Tuple{v, Vararg{Any}}, -1, world)]
            else
                continue
            end
            for m in ms
                if m.module in targets && !(m in seen)
                    push!(seen, m)
                    push!(out, m)
                end
            end
        end
    end
    return out
end

"""
    globalrefs(statement) -> Vector{GlobalRef}

Every `GlobalRef` in one lowered-IR statement, including those nested inside an `Expr`.
"""
function globalrefs(st)
    found = GlobalRef[]
    walk(x) = x isa GlobalRef ? push!(found, x) :
              x isa Expr ? foreach(walk, x.args) : nothing
    walk(st)
    return found
end

"""
    enclosers(irs) -> Dict{Core.TypeName, Method}

For each closure type, the method whose lowered IR constructs it: the method that encloses the
closure. `irs` holds each method with its lowered IR. The name of a closure type starts with `#`;
a callable struct that subtypes `Function` has no encloser, so its call method keeps its name.
"""
function enclosers(irs)
    own = Set(selftype(m) for (m, _) in irs)
    out = Dict{Core.TypeName, Method}()
    for (m, ir) in irs, st in ir.code, g in globalrefs(st)
        isdefined(g.mod, g.name) || continue
        v = getfield(g.mod, g.name)
        v isa Type || continue
        T = Base.unwrap_unionall(v)
        T isa DataType && T <: Function && T.name in own && T.name !== selftype(m) &&
            startswith(string(T.name.name), '#') || continue
        out[T.name] = m
    end
    return out
end

"""
    callers(target::Function, targets) -> Vector{String}

Every method defined in `targets` whose lowered IR references `target`, as
`module.name @ file:line`. Matching is on the `GlobalRef`, not on the printed form of the
statement, so a variable that merely shares the name does not match. A call inside a closure is
reported under the name of the outermost method that encloses it, at the closure's file and line,
or at that method's where the closure has none: a comprehension's or a generator's closure
carries file `none` and line 0.
"""
function callers(target::Function, targets)
    name = nameof(target)
    owner = parentmodule(target)
    irs = Tuple{Method, Core.CodeInfo}[]
    for m in methods_defined_in(targets)
        ir = try
            Base.uncompressed_ir(m)
        catch
            continue
        end
        push!(irs, (m, ir))
    end
    encloser = enclosers(irs)
    out = String[]
    for (m, ir) in irs
        for st in ir.code, g in globalrefs(st)
            g.name === name || continue
            resolves = g.mod === owner ||
                       (isdefined(g.mod, name) && getfield(g.mod, name) === target)
            resolves || continue
            e = m
            while haskey(encloser, selftype(e))
                e = encloser[selftype(e)]
            end
            at = m.line > 0 ? m : e
            push!(out, string(e.module, ".", e.name, " @ ", basename(string(at.file)), ":",
                at.line))
            break
        end
    end
    return sort(unique(out))
end

"""
    dead(target::Function, targets) -> Bool

`true` when nothing loaded calls `target`. Read the caveats in this file's header before
reporting that as dead code: it is a statement about the running system, not about the tree.
"""
dead(target::Function, targets) = isempty(callers(target, targets))
