"""The cases of `harness.forge`: `render` with `git credential` on scratch stores and `harness
install` on scratch HOMEs."""

import os
import pathlib
import secrets
import stat
import subprocess
import tempfile
from collections.abc import Callable

from harness import HarnessError, fsutil, install_cases, network
from harness.forge import DEFAULT, GIST, GIT, GITHUB, HOST, RENDERED, RENDERED_MODE, STORE, SUFFIX, render

Check = Callable[[object, str], None]
# The exit status of `harness install` on a refusal.
REFUSED = 2
# A credential helper before the rendered file that answers every URL: a section that does not
# clear it lets it through.
GENERIC = "GENERIC"
GENERIC_HELPER = f'[credential]\n\thelper = "!f() {{ echo username=u; echo password={GENERIC}; }}; f"\n'


def fake_token(name: str) -> str:
    """A token for the cases, made at run time, so that no token-shaped literal is in the tree."""
    return f"T-{name}-{secrets.token_hex(4)}"


def store_file(store: pathlib.Path, host: str, name: str, token: str, mode: int = 0o600) -> pathlib.Path:
    """`<store>/<host>/<name>.store` with the line of `token` for `host`, and mode `mode`."""
    user = "oauth2" if host != GITHUB else "x-access-token"
    path = store / host / f"{name}{SUFFIX}"
    path.parent.mkdir(parents=True, exist_ok=True)
    fsutil.write_private(path, f"https://{user}:{token}@{host}\n".encode(), mode)
    return path


class Git:
    """`git credential` with the configuration `GENERIC_HELPER` and an include of the rendered
    file of `store`, in a scratch home below `root`, reading none of the user's configuration."""

    def __init__(self, root: pathlib.Path, store: pathlib.Path):
        self.home = root / "home"
        self.home.mkdir(parents=True)
        self.rendered = root / "forge.gitconfig"
        self.text = render(store)
        self.rendered.write_text(self.text)
        self.config = root / "config"
        self.config.write_text(f"{GENERIC_HELPER}[include]\n\tpath = {self.rendered}\n")

    def run(self, action: str, given: str) -> subprocess.CompletedProcess[str]:
        """`git credential <action>` with `given` on stdin."""
        return subprocess.run(
            [GIT, "credential", action],
            input=given,
            capture_output=True,
            text=True,
            env={
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "HOME": str(self.home),
                "GIT_CONFIG_GLOBAL": str(self.config),
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_TERMINAL_PROMPT": "0",
            },
            timeout=60,
            check=False,
        )

    def fill(self, url: str) -> str | None:
        """The password that `git credential fill` gives for `url`, or None where it gives none."""
        p = self.run("fill", f"url={url}\n\n")
        found = [line[len("password=") :] for line in p.stdout.splitlines() if line.startswith("password=")]
        return found[0] if p.returncode == 0 and found else None


def fill_cases(check: Check, root: pathlib.Path) -> None:
    """`render` on a store with an owner, a default, a GitLab group and a file that is no store
    file, with `GENERIC_HELPER`
    before it: each URL's password, a `reject` that keeps the owner's file, and a store without a
    default; a store path that holds a space, quotes and a backslash; and a store without
    `github.com`, which gets no section of gist."""
    # The helper quotes the path for the shell and escapes it for the configuration file.
    store = root / 'a "q" \\b\'s store'
    tokens = {name: fake_token(name) for name in ("Example-A", DEFAULT, "group-a")}
    owner = store_file(store, GITHUB, "Example-A", tokens["Example-A"])
    store_file(store, GITHUB, DEFAULT, tokens[DEFAULT])
    store_file(store, "gitlab.example.org", "group-a", tokens["group-a"])
    # A file that is no store file, which `render` leaves alone.
    (store / GITHUB / "notes.txt").write_text("notes\n")
    git = Git(root / "full", store)
    for url, want, label in [
        (
            "https://github.com/Example-A/repo.git",
            tokens["Example-A"],
            "the owner of a store file gets its token",
        ),
        (
            "https://github.com/stranger/repo.git",
            tokens[DEFAULT],
            "an owner without a file gets the default's",
        ),
        ("https://gist.github.com/x.git", None, "a gist URL gets no password"),
        (
            "https://gitlab.example.org/group-a/sub/repo.git",
            tokens["group-a"],
            "a project below the GitLab group of a store file gets the group's token",
        ),
        ("https://gitlab.example.org/other/repo.git", None, "another group of that host gets no password"),
    ]:
        got = git.fill(url)
        check(got == want, f"{label}: {url} -> {got == want}")
    before = owner.read_bytes()
    p = git.run(
        "reject",
        "protocol=https\nhost=github.com\npath=Example-A/repo.git\nusername=x-access-token\n"
        f"password={tokens['Example-A']}\n\n",
    )
    check(
        p.returncode == 0 and owner.read_bytes() == before,
        f"a reject for Example-A keeps the line of Example-A.store: {p.returncode}, "
        f"{owner.read_bytes() == before}",
    )

    lone = root / "lone"
    store_file(lone, GITHUB, "Example-A", tokens["Example-A"])
    git = Git(root / "no-default", lone)
    got = git.fill("https://github.com/stranger/repo.git")
    host = '[credential "https://github.com"]\n\thelper =\n['
    check(
        got is None and host in git.text,
        f"without default.store, an owner without a file gets no password, and the host's section holds "
        f"only the reset: {got is None}, {host in git.text}",
    )
    check(
        git.fill("https://github.com/Example-A/repo.git") == tokens["Example-A"],
        "without default.store, the owner of a store file still gets its token",
    )

    gitlab = root / "gitlab"
    store_file(gitlab, "gitlab.example.org", "group-a", tokens["group-a"])
    text = render(gitlab)
    check(GIST not in text, f"a store without github.com renders no section of {GIST}")


class Install:
    """`harness install --apply` on scratch HOMEs below `root` whose profile chooses claude."""

    def __init__(self, check: Check, root: pathlib.Path):
        self.scratch = install_cases.Scratch(check, root)
        self.scratch.tmp.mkdir(parents=True)

    def fresh(self) -> tuple[pathlib.Path, pathlib.Path]:
        """A fresh scratch base and its home's token store directory, which does not exist yet."""
        base = self.scratch.fresh()[0]
        profile = base / "profile.toml"
        text = profile.read_text()
        head = text[: text.index("\n[setup]\n")]
        profile.write_text(f'{head}\n[setup]\nfrontends = ["claude"]\ncomponents = ["julia"]\n')
        return base, base / "home" / STORE

    @staticmethod
    def apply(base: pathlib.Path) -> tuple[int | None, str]:
        """`harness install --apply` on `base`."""
        return install_cases.Scratch.run(base, "--apply")


def install_refusal_cases(check: Check, root: pathlib.Path) -> None:
    """`harness install --apply` with a store file that others or the group can read, also through
    a symbolic link, one named `-x.store`, one whose line names another host, one with a second
    line, one whose line ends in CR LF or a lone CR, a FIFO, a host directory whose name is no host
    name or holds a capital, a directory at the rendered file, and, where the user is not root, a
    store or host directory that cannot be listed: each exits 2, names the path and writes nothing.
    With a valid store and a `~/.gitconfig` without the include, or with an include of another
    file only, the notice and the rendered file; with the include, no notice; a `default.store`
    that is a symbolic link to a file of mode 600 renders."""
    installs = Install(check, root)
    token = fake_token("a")
    for label, make, words in refusals(token):
        base, store = installs.fresh()
        named = make(store)
        try:
            code, out = installs.apply(base)
        finally:
            unlock(store)
        written = [
            p
            for p in (base / "home" / RENDERED, base / "home" / ".claude" / "settings.json")
            if p.exists() and p != named
        ]
        check(
            code == REFUSED
            and "Traceback" not in out
            and str(named) in out
            and all(w in out for w in words)
            and token not in out
            and not written,
            f"{label}: the install exits 2, names the file{' and its mode' if words else ''}, names no "
            f"token and writes nothing: {code}, {out.strip().splitlines()[-1:]}, {written}",
        )
    notice_cases(check, installs, token)


def unlock(store: pathlib.Path) -> None:
    """Give the directories of `store` back the mode that lets the scratch directory go."""
    if store.is_dir() and not store.is_symlink():
        store.chmod(0o700)
        for p in store.iterdir():
            if p.is_dir() and not p.is_symlink():
                p.chmod(0o700)


def refusals(token: str) -> list[tuple[str, Callable[[pathlib.Path], pathlib.Path], list[str]]]:
    """[(label, make, words)] of the stores that the install refuses: `make(store)` writes one
    below the store directory `store`, which does not exist yet, with `token`, and gives the path
    that the refusal names; `words` are the other words of its line."""

    def readable(store: pathlib.Path) -> pathlib.Path:
        return store_file(store, GITHUB, "Example-A", token, 0o644)

    def group_readable(store: pathlib.Path) -> pathlib.Path:
        return store_file(store, GITHUB, "Example-A", token, 0o640)

    def two_lines(store: pathlib.Path) -> pathlib.Path:
        path = store_file(store, GITHUB, "Example-A", token)
        line = f"https://x-access-token:{token}@github.com\n"
        fsutil.write_private(path, (line + line).encode())
        return path

    def rendered_directory(store: pathlib.Path) -> pathlib.Path:
        store_file(store, GITHUB, DEFAULT, token)
        directory = store.parent / RENDERED.name
        directory.mkdir()
        return directory

    def dashed(store: pathlib.Path) -> pathlib.Path:
        return store_file(store, GITHUB, "-x", token)

    def write_line(host: str, name: str, content: str) -> Callable[[pathlib.Path], pathlib.Path]:
        def make(store: pathlib.Path) -> pathlib.Path:
            path = store_file(store, host, name, token)
            fsutil.write_private(path, content.encode())
            return path

        return make

    def host_dir(host: str) -> Callable[[pathlib.Path], pathlib.Path]:
        def make(store: pathlib.Path) -> pathlib.Path:
            store_file(store, host, DEFAULT, token)
            return store / host

        return make

    def bad_host(store: pathlib.Path) -> pathlib.Path:
        # With no store file in it, only the check of the directory's name refuses it.
        (store / "bad host").mkdir(parents=True)
        return store / "bad host"

    def fifo(store: pathlib.Path) -> pathlib.Path:
        path = store / GITHUB / f"Example-A{SUFFIX}"
        path.parent.mkdir(parents=True)
        os.mkfifo(path, 0o600)
        return path

    def linked_readable(store: pathlib.Path) -> pathlib.Path:
        # The link's own mode is not the file's: the file it names is readable by others.
        target = store_file(store.parent / "elsewhere", GITHUB, "account", token, 0o644)
        link = store / GITHUB / f"{DEFAULT}{SUFFIX}"
        link.parent.mkdir(parents=True)
        link.symlink_to(target)
        return link

    def unlistable_store(store: pathlib.Path) -> pathlib.Path:
        store_file(store, GITHUB, DEFAULT, token)
        store.chmod(0o300)
        return store

    def unlistable_host(store: pathlib.Path) -> pathlib.Path:
        store_file(store, GITHUB, DEFAULT, token)
        (store / GITHUB).chmod(0o300)
        return store / GITHUB

    made: list[tuple[str, Callable[[pathlib.Path], pathlib.Path], list[str]]] = [
        ("a store file of mode 644", readable, ["644"]),
        ("a store file of mode 640", group_readable, ["640"]),
        ("a store file named -x.store", dashed, []),
        (
            "a store file whose line names another host",
            write_line(GITHUB, "Example-A", f"https://x-access-token:{token}@github.example.org\n"),
            [],
        ),
        ("a store file with a second line", two_lines, []),
        (
            "a store file whose line ends in CR LF",
            write_line(GITHUB, "Example-A", f"https://x-access-token:{token}@github.com\r\n"),
            [],
        ),
        (
            "a store file whose line ends in a lone CR",
            write_line(GITHUB, "Example-A", f"https://x-access-token:{token}@github.com\r"),
            [],
        ),
        ("a store file that is a FIFO", fifo, []),
        ("default.store, a symbolic link to a file of mode 644", linked_readable, ["644"]),
        ("a host directory whose name is no host name", bad_host, []),
        ("a host directory whose name holds a capital", host_dir("GitHub.com"), []),
        ("a host directory with a trailing hyphen in a label", host_dir("foo-.example"), []),
        ("a host directory ending in a hyphen", host_dir("example-"), []),
        (
            "a store file whose user holds %",
            write_line(GITHUB, "Example-A", f"https://u%41:{token}@github.com\n"),
            [],
        ),
        (
            "a store file whose user holds NUL",
            write_line(GITHUB, "Example-A", f"https://u\0v:{token}@github.com\n"),
            [],
        ),
        (
            "a store file whose token holds +",
            write_line(GITHUB, "Example-A", f"https://x-access-token:{token}+x@github.com\n"),
            [],
        ),
        (
            "a store file whose token holds =",
            write_line(GITHUB, "Example-A", f"https://x-access-token:{token}=x@github.com\n"),
            [],
        ),
        (
            "a store file whose token holds %",
            write_line(GITHUB, "Example-A", f"https://x-access-token:{token}%41@github.com\n"),
            [],
        ),
        ("a directory at the rendered file", rendered_directory, []),
    ]
    # Root lists a directory of mode 300, so these two refuse nothing there.
    if os.geteuid() != 0:
        made += [
            ("a store directory that cannot be listed", unlistable_store, []),
            ("a host directory that cannot be listed", unlistable_host, []),
        ]
    return made


def notice_cases(check: Check, installs: Install, token: str) -> None:
    """The notice of `harness install --apply` with a valid store, a symbolic link as
    `default.store`, and no store, as `install_refusal_cases` describes them."""
    base, store = installs.fresh()
    store_file(store, GITHUB, DEFAULT, token)
    code, out = installs.apply(base)
    rendered = base / "home" / RENDERED
    lines = [line for line in out.splitlines() if "forge.gitconfig" in line and "does not include" in line]
    check(
        code == 0
        and len(lines) == 1
        and rendered.is_file()
        and rendered.read_text() == render(store)
        and stat.S_IMODE(rendered.stat().st_mode) == RENDERED_MODE,
        f"a valid store and a ~/.gitconfig without the include: exit 0, one notice line, and the "
        f"rendered file of mode 600: {code}, {lines}, {rendered.is_file()}",
    )
    (base / "home" / ".gitconfig").write_text("[include]\n\tpath = ~/.config/other.gitconfig\n")
    code, out = installs.apply(base)
    check(
        code == 0 and out.count("does not include") == 1,
        f"with an include of another file only in ~/.gitconfig, the notice: {code}",
    )
    (base / "home" / ".gitconfig").write_text(
        "[include]\n\tpath = ~/.config/research-harness/forge.gitconfig\n"
    )
    code, out = installs.apply(base)
    check(
        code == 0 and "does not include" not in out,
        f"with the include in ~/.gitconfig, no notice: {code}",
    )
    base = installs.fresh()[0]
    code, out = installs.apply(base)
    check(
        code == 0 and "does not include" not in out and not (base / "home" / RENDERED).exists(),
        f"without the store directory, no rendered file and no notice: {code}",
    )
    base, store = installs.fresh()
    target = store_file(base / "elsewhere", GITHUB, "account", token)
    (store / GITHUB).mkdir(parents=True)
    (store / GITHUB / f"{DEFAULT}{SUFFIX}").symlink_to(target)
    code, out = installs.apply(base)
    rendered = base / "home" / RENDERED
    check(
        code == 0 and rendered.is_file() and rendered.read_text() == render(store),
        f"default.store, a symbolic link to a file of mode 600: the install renders it: {code}, "
        f"{out.strip().splitlines()[-1:]}",
    )


def validation_cases(check: Check, root: pathlib.Path) -> None:
    """Direct `render()` checks for unified host and store-line validation: `forge.HOST` is
    `network.LOWER_HOST`, trailing-hyphen host directories and invalid `<user>`/`<token>` lines
    raise `HarnessError` without leaking tokens, and tokens using all of `[A-Za-z0-9_.-]` pass."""
    check(HOST is getattr(network, "LOWER_HOST", None), "forge.HOST reuses network.LOWER_HOST")
    token = fake_token("v")
    good = root / "good"
    store_file(good, GITHUB, "Example-A", f"{token}_a.b-c")
    check(
        "Example-A.store" in render(good),
        "render accepts a token using letters, digits, _, . and -",
    )
    for tag, host, line in [
        ("trailing-hyphen-label", "foo-.example", f"https://oauth2:{token}@foo-.example\n"),
        ("trailing-hyphen-host", "example-", f"https://oauth2:{token}@example-\n"),
        ("percent-user", GITHUB, f"https://u%41:{token}@github.com\n"),
        ("nul-user", GITHUB, f"https://u\0v:{token}@github.com\n"),
        ("plus-token", GITHUB, f"https://x-access-token:{token}+x@github.com\n"),
        ("equals-token", GITHUB, f"https://x-access-token:{token}=x@github.com\n"),
        ("percent-token", GITHUB, f"https://x-access-token:{token}%41@github.com\n"),
    ]:
        store = root / tag
        path = store / host / f"{DEFAULT}{SUFFIX}"
        path.parent.mkdir(parents=True)
        fsutil.write_private(path, line.encode())
        try:
            render(store)
            err = None
        except HarnessError as e:
            err = str(e)
        expected = str(store / host) if "hyphen" in tag else str(path)
        check(
            err is not None and expected in err and token not in err,
            f"render refuses {tag}, naming {expected} and no token: {err!r}",
        )


def selftest() -> tuple[int, int]:
    """`render` with `git credential` on scratch stores, and `harness install` on scratch HOMEs:
    (cases, wrong)."""
    n = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal n, wrong
        n += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  forge: {label}")

    with tempfile.TemporaryDirectory(prefix="harness-forge-") as tmp:
        root = pathlib.Path(tmp)
        fill_cases(check, root / "fill")
        validation_cases(check, root / "validation")
        install_refusal_cases(check, root / "install")
    return n, wrong
