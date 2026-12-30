"""The cases of `harness.githooks`: delegates to `harness.githooks_cases`."""

from harness import githooks_cases


def selftest() -> tuple[int, int]:
    """The cases of `githooks_cases`: (number of cases, number wrong)."""
    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total, wrong = total + 1, wrong + (not ok)
        print(f"{'ok ' if ok else 'BAD'}  githooks: {label}")

    githooks_cases.cases(check)
    return total, wrong
