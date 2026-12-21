#!/usr/bin/env julia
#
# Checks for julia-callers.jl, on a fixture module that this file defines:
#
#   julia --startup-file=no scripts/julia-callers-test.jl
#
# The fixture calls one function from a plain method, from each kind of closure — a
# comprehension, a generator, a `do` block, an anonymous function — and from a module-qualified
# method of a `Base` function, from a comprehension inside a `do` block, and from the call method
# of a callable struct, which a method that constructs the struct does not enclose. It also holds
# a function called only inside a closure, for `dead`, and a method whose local variable shares
# the function's name, which is no call.

using Test

include(joinpath(@__DIR__, "julia-callers.jl"))

module Fixture

struct Box end

target(x) = x

plain(x) = target(x)
comprehension(xs) = [target(x) for x in xs]
generator(xs) = sum(target(x) for x in xs)
doblock(xs) = map(xs) do x
    target(x)
end
anonymous(xs, c) = map(x -> target(x) + c, xs)
Base.length(::Box) = target(1)
nested(xss) = map(xss) do xs
    [target(x) for x in xs]
end
struct Callable <: Function end
(::Callable)(x) = target(x)
makecallable() = Callable()

hidden(x) = x
onlyclosure(xs) = [hidden(x) for x in xs]

unused(x) = x

shadow(xs) = (target = 2; [target + x for x in xs])

end

"The `module.name` part of each line of `callers`."
names_of(lines) = Set(first(split(l, " @ ")) for l in lines)

@testset "julia-callers.jl" verbose = true begin
    found = callers(Fixture.target, [Fixture])

    @testset "every caller, each under the name of the method that encloses the call" begin
        @test names_of(found) == Set("Main.Fixture." .* [
            "plain", "comprehension", "generator", "doblock", "anonymous", "length", "nested",
            "Callable"])
    end

    @testset "a local variable of the same name is no call" begin
        @test !any(l -> occursin("shadow", l), found)
    end

    @testset "a caller's location is in this file" begin
        @test all(l -> occursin(r" @ julia-callers-test\.jl:\d+$", l), found)
        @test all(l -> !endswith(l, ":0"), found)
    end

    @testset "dead" begin
        @test !dead(Fixture.hidden, [Fixture])
        @test callers(Fixture.hidden, [Fixture]) |> names_of == Set(["Main.Fixture.onlyclosure"])
        @test dead(Fixture.unused, [Fixture])
    end
end
