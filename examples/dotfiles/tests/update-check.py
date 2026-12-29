#!/usr/bin/env python3
"""Test dotfiles-update and dotfiles-merge against scratch remotes, never against the home directory.

Run it with Python 3.11 or later, from any directory:

    python3 tests/update-check.py

It needs chezmoi, git, bash, ssh-keygen and shellcheck. Both scripts are rendered with `chezmoi
execute-template` for the template host (their own --config, --source, --destination and
--persistent-state under $TMPDIR), dotfiles-merge with the world's own signing_key and
sk_provider as host data. Each case builds a world under $TMPDIR: a bare remote; an author clone
that commits and pushes; a scratch HOME whose ~/.local/share/chezmoi is a clone of the remote,
with ~/.config/git/allowed_signers, ~/.gitconfig and both scripts in ~/.local/bin; a `chezmoi`
stub that logs each call; and a gpg.ssh.program that logs the SSH_SK_PROVIDER of each signature
before it runs ssh-keygen. The keys are throwaway ed25519 keys that ssh-keygen makes in the run,
under $TMPDIR: "listed" is in the applied allowed_signers, "other" is not. A script runs with
standard input on a pseudo-terminal, where the test writes the answers (^D is the end of input),
or on a pipe for the cases without a terminal.

Checks:
  1. An unsigned commit on main stops dotfiles-update: exit non-zero, a message that names the
     commit, no chezmoi call, HEAD of the source unchanged.
  2. A commit signed by the other key stops it the same way, and so does a good OpenPGP or X.509
     signature that the host's gpg or gpgsm (a stand-in that trusts every key) reads as G.
  3. A signed tip over an unsigned first-parent commit stops it the same way.
  4. A main that is not a fast-forward of HEAD stops it the same way.
  5. All first-parent commits signed by the listed key (also a signed --no-ff merge of unsigned
     branch commits, and a gitconfig with gpg.minTrustLevel = ultimate or log.showSignature =
     true): `chezmoi diff` runs, then `chezmoi apply` only after the answer y; n, an empty line,
     the end of input and yes apply nothing.
  6. Standard input not a terminal: the script stops before `git fetch` (origin/main of the source
     does not move).
  7. An incoming commit that adds the other key to the source's allowed_signers does not make a
     commit signed by the other key pass, in one commit or in two.
  The decided edges: a fetch that fails, HEAD equal to origin/main, and a missing, empty or
  comment-only allowed_signers (the guard's message, and no commit's). And a remote main that
  moves to an unsigned commit right after the fetch: the checked commit is merged.
  9. bash -n and shellcheck -S warning pass on the three scripts, rendered for every host that
     receives them.
  11. dotfiles-merge <branch>: it stops without a terminal, with local changes (a modified and an
      untracked file), and when HEAD is not main at origin/main (main moved on the remote, a local
      commit, or a detached HEAD), each with no merge and no push. Otherwise it prints the log and
      the diff and asks; on y it prints the line that names the key, the branch and its commit,
      makes a --no-ff merge whose %G? is G for the listed key, pushes main, and runs the step of
      clause 5; on n, an empty line or the end of input the remote's main is unchanged. The
      decided edges: a branch the remote lacks, never or no longer after the source fetched it
      (stops before the question), a branch main contains (exit 0), a conflict (merge aborted), a
      signing key that does not exist and one that allowed_signers does not list (no merge commit
      stays), and a refused push (the local merge stays, named, and nothing is applied).
  12. `chezmoi diff` and `chezmoi apply` are called once in the source outside dotfiles-absorb,
      in the shared template, and both scripts include it; dotfiles-absorb calls no
      `chezmoi apply`.
  13. dotfiles-merge reads the signing key and SSH_SK_PROVIDER from the host data: with an empty
      signing_key, or a host entry without one (rendered from a copy of the source whose
      machines.toml lacks the line), it stops before the fetch with one line that names
      signing_key; a signing_key under ~ signs; an empty or absent sk_provider leaves
      SSH_SK_PROVIDER unset for the signature, and a non-empty one sets it; a quote, a $ or a
      backtick in either value stays text in the script. With sk_provider set to
      /usr/lib/ssh-keychain.dylib, a LocalAuthentication refusal stops before the fetch with the
      reason; ok and non-LocalAuthentication errors proceed to sign; a failed signature check
      notes that /usr/lib/ssh-keychain.dylib writes an empty signature when Touch ID is
      unavailable or cancelled; another provider never runs osascript and prints no such note.
  14. .chezmoitemplates/gitconfig-signing gives the template host gpg.format ssh, the applied
      allowed_signers and user.signingkey from the host data, and another host no signing key.
  15. .chezmoiignore keeps kit.toml and tests/ from every machine and dotfiles-merge from every
      host but the template host, and ends with the lines of .chezmoitemplates/chezmoiignore.local.
  16. A review cut short, with GIT_PAGER set to a pager that quits after one line of a review
      larger than a pipe's 64 KB: dotfiles-merge on its log and diff prints the line "you quit
      the review early; nothing is merged" and exits 1, with no question, no signature, no merge,
      no push and no chezmoi call; dotfiles-merge on `chezmoi diff` after the push, and
      dotfiles-update on `chezmoi diff`, print the line that names chezmoi diff and chezmoi apply
      and exit 1 with no apply. A pager that reads to the end reaches the question; a `chezmoi
      diff` that fails stops dotfiles-update with its own status and no such line. A mutant that
      drops the line, and one that turns the stop into a pass, fail each case of the cut review.
  17. dotfiles-absorb, with the real chezmoi behind the logging stub and a source applied in the
      scratch HOME: a live edit of a plain file is re-added and committed on a new branch
      absorb/<host>-<time> that is pushed, unsigned, with HEAD back on main and the remote's main
      unchanged; a live edit of a template, and a file changed live and in the source, are listed
      with `chezmoi merge` and not re-added; a source change not applied is not absorbed; no
      `chezmoi apply` runs and no live file changes. After the push it opens the request, with
      stubs of gh and glab that log their arguments, working directory, GITLAB_HOST and
      GITLAB_TOKEN, and that fail on --fill: for an origin that is a local path, glab runs once in
      the source with its own login, with the pushed commit's subject as the title and its body as
      the text. On n, an empty line or the end of input nothing is pushed and the source is as
      before. With no live edit, or only a template's, it asks nothing and exits 0, and a live
      symlink is not absorbed. A template merged into the source by hand is committed, unsigned
      under commit.gpgsign = true, and for an origin on github.com (an insteadOf rewrite to the
      scratch remote) gh runs `pr create` once. For an https:// origin on a GitLab host (an
      insteadOf rewrite too) whose credential helper in the source gives a password, glab runs
      once with the password as GITLAB_TOKEN and the host as GITLAB_HOST, and the password is on
      no output; glab's other token, host, protocol and TLS variables that the caller exports do
      not reach it, and the caller's GLAB_CONFIG_DIR is replaced by a new empty one that is gone
      after the run; with no password, and for an ssh:// origin, glab runs with its own login; when
      glab fails, and when gh fails on an origin on github.com (with no password), absorb exits 1
      and names the pushed branch and the command that opens the request, which bash parses back
      to the title of a subject with quotes. It stops without a
      terminal (before the fetch), on an argument (exit 2), on a detached HEAD, on a main ahead
      of and one diverged from origin/main, on an untracked, a
      deleted, a staged deleted, an added and a renamed file, on a review quit early (the line),
      and on a chezmoi diff that fails (its status), each before the question; a main behind
      origin/main is allowed, and a refused push leaves the local branch, named, and HEAD on main.
"""

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

SOURCE = pathlib.Path(__file__).resolve().parent.parent
UPDATE = SOURCE / "dot_local" / "bin" / "executable_dotfiles-update.tmpl"
MERGE = SOURCE / "dot_local" / "bin" / "executable_dotfiles-merge.tmpl"
ABSORB = SOURCE / "dot_local" / "bin" / "executable_dotfiles-absorb.tmpl"
SHARED = SOURCE / ".chezmoitemplates" / "dotfiles-update-steps.sh"
SIGNING = SOURCE / ".chezmoitemplates" / "gitconfig-signing"
SHARED_INCLUDE = '{{ template "dotfiles-update-steps.sh" . }}'
SIGNERS_SOURCE = "dot_config/git/allowed_signers"
PRINCIPAL = "owner@example.org"
BASE_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
EOF = "\x04"  # ^D on a pseudo-terminal; on a pipe, the end of the written answers
TERMINAL_TEST = "if [ ! -t 0 ]; then"
UNSET = "<unset>"  # what the logging gpg.ssh.program writes for an unset SSH_SK_PROVIDER

failures = []
# Set in main: "root", the scratch directory of the whole run; "pty", whether a pseudo-terminal
# opens here.
RUN = {}
KEYS = {}  # name -> private key path
SCRIPTS = {}  # script name -> rendered text for the template host, with the listed key


def fail(message):
    failures.append(message)
    print(f"  FAIL: {message}")


def ok(message):
    print(f"  ok: {message}")


def check(condition, message):
    if condition:
        ok(message)
    else:
        fail(message)
    return condition


def machines_data():
    with (SOURCE / ".chezmoidata" / "machines.toml").open("rb") as handle:
        return tomllib.load(handle)


DATA = machines_data()
TEMPLATE_HOST = DATA["template_host"]


# ---------------------------------------------------------------- helpers ----


def scratch(name):
    return pathlib.Path(tempfile.mkdtemp(prefix=f"{name}-", dir=RUN["root"]))


def must(cmd, env, cwd=None):
    result = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=cwd, check=False, timeout=60)
    if result.returncode != 0:
        raise RuntimeError(f"{' '.join(map(str, cmd))}: {result.stderr.strip()}")
    return result.stdout.strip()


def render(template, host, entry=None, source=SOURCE):
    """Render a template of `source` for a host with chezmoi; `entry` adds to the host's data.
    Return the text."""
    os_name = DATA["machines"].get(host, {}).get("os") or (entry or {}).get("os", "linux")
    work = scratch("chezmoi")
    (work / "chezmoi.toml").write_text("")
    home = "/Users/me" if os_name == "darwin" else "/home/example"
    data = {"chezmoi": {"hostname": host, "os": os_name, "homeDir": home}}
    if entry is not None:
        data["machines"] = {host: entry}
    cmd = [
        "chezmoi",
        "--config",
        str(work / "chezmoi.toml"),
        "--source",
        str(source),
        "--destination",
        str(work / "home"),
        "--persistent-state",
        str(work / "state.boltdb"),
        "--no-tty",
        "--override-data",
        json.dumps(data),
        "execute-template",
    ]
    result = subprocess.run(
        cmd, capture_output=True, text=True, input=template.read_text(), check=False, timeout=60
    )
    if result.returncode != 0:
        raise RuntimeError(f"{template.name} does not render for {host}: {result.stderr.strip()}")
    return result.stdout


def signing_data(key, sk_provider=""):
    return {"signing_key": key, "sk_provider": sk_provider}


def source_without(key):
    """A copy of the source whose machines.toml has no line `key = ...`, so the template host's
    entry has no `key`: --override-data adds to the data and cannot remove a key."""
    copy = scratch("source") / "source"
    shutil.copytree(SOURCE, copy, ignore=shutil.ignore_patterns("tests", ".git"))
    machines = copy / ".chezmoidata" / "machines.toml"
    machines.write_text(
        "".join(
            line
            for line in machines.read_text().splitlines(keepends=True)
            if line.split("=")[0].strip() != key
        )
    )
    with machines.open("rb") as handle:
        if key in tomllib.load(handle)["machines"][TEMPLATE_HOST]:
            raise RuntimeError(f"{machines}: the template host still has {key}")
    return copy


def make_key(name):
    directory = RUN["root"] / "keys"
    directory.mkdir(exist_ok=True)
    path = directory / name
    must(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", str(path)], dict(os.environ))
    return path


def signer_line(key):
    kind, blob = pathlib.Path(f"{key}.pub").read_text().split()[:2]
    return f'{PRINCIPAL} namespaces="git" {kind} {blob}\n'


def base_env(home, gitconfig=None):
    env = {
        "HOME": str(home),
        "PATH": BASE_PATH,
        "LANG": "C",
        "TMPDIR": str(RUN["root"]),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
    }
    if gitconfig is not None:
        env["GIT_CONFIG_GLOBAL"] = str(gitconfig)
    return env


class World:
    """A bare remote, an author clone, and a scratch HOME with the applied source. `signingkey`
    is the signing_key of the host data that dotfiles-merge is rendered with: a key name, a path
    below the world's root, or the text itself when `literal` is true."""

    def __init__(self, name, signingkey="listed", sk_provider="", *, literal=False):
        self.root = scratch(name)
        self.remote = self.root / "remote.git"
        self.author = self.root / "author"
        self.home = self.root / "home"
        self.source = self.home / ".local" / "share" / "chezmoi"
        self.bindir = self.root / "bin"
        self.log = self.root / "chezmoi.log"
        self.providers = self.root / "sk-provider.log"
        self.signers = self.home / ".config" / "git" / "allowed_signers"

        author_home = self.root / "author-home"
        author_home.mkdir()
        author_config = self.root / "author.gitconfig"
        author_config.write_text("[user]\n\tname = Author\n\temail = author@test\n[gpg]\n\tformat = ssh\n")
        self.author_env = base_env(author_home, author_config)

        must(["git", "init", "-q", "--bare", "-b", "main", str(self.remote)], self.author_env)
        must(["git", "clone", "-q", str(self.remote), str(self.author)], self.author_env)
        must(["git", "switch", "-q", "-c", "main"], self.author_env, self.author)
        self.commit(
            "initial",
            key="listed",
            files={SIGNERS_SOURCE: signer_line(KEYS["listed"]), "dot_zshrc": "# zshrc\n"},
        )
        self.push()

        self.signers.parent.mkdir(parents=True)
        self.signers.write_text(signer_line(KEYS["listed"]))
        # The program that signs and verifies SSH signatures: it logs the SSH_SK_PROVIDER of each
        # signature, then runs ssh-keygen.
        program = self.root / "ssh-program"
        program.write_text(
            "#!/bin/sh\n"
            'case " $* " in *" -Y sign "*) '
            f'echo "${{SSH_SK_PROVIDER-{UNSET}}}" >> "{self.providers}" ;; esac\n'
            'exec ssh-keygen "$@"\n'
        )
        program.chmod(0o755)
        (self.home / ".gitconfig").write_text(
            "[user]\n\tname = Owner\n\temail = owner@test\n"
            "[gpg]\n\tformat = ssh\n"
            f'[gpg "ssh"]\n\tallowedSignersFile = ~/.config/git/allowed_signers\n'
            f"\tprogram = {program}\n"
        )
        self.env = base_env(self.home)
        self.env["PATH"] = f"{self.bindir}:{BASE_PATH}"
        must(["git", "clone", "-q", str(self.remote), str(self.source)], self.env)

        self.bindir.mkdir()
        stub = self.bindir / "chezmoi"
        stub.write_text(f'#!/bin/sh\necho "$*" >> "{self.log}"\n')
        stub.chmod(0o755)
        if literal:
            key = signingkey
        elif signingkey in KEYS:
            key = str(KEYS[signingkey])
        else:
            key = str(self.root / signingkey)
        self.scripts = dict(SCRIPTS)
        if (key, sk_provider) != (str(KEYS["listed"]), ""):
            self.scripts["dotfiles-merge"] = render(MERGE, TEMPLATE_HOST, signing_data(key, sk_provider))
        local_bin = self.home / ".local" / "bin"
        local_bin.mkdir(parents=True)
        for script, text in self.scripts.items():
            path = local_bin / script
            path.write_text(text)
            path.chmod(0o755)

    # -- the author's side
    def commit(self, message, key=None, files=None, cwd=None):
        cwd = cwd or self.author
        env = self.author_env if cwd == self.author else self.env
        for path, text in (files or {}).items():
            target = cwd / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)
            must(["git", "add", path], env, cwd)
        cmd = ["git"]
        if key is not None:
            cmd += ["-c", f"user.signingkey={KEYS[key]}"]
        cmd += ["commit", "-q", "-m", message]
        if key is not None:
            cmd.append("-S")
        if not files:
            cmd.append("--allow-empty")
        must(cmd, env, cwd)
        return must(["git", "rev-parse", "HEAD"], env, cwd)

    def push(self, ref="main", *, force=False):
        cmd = ["git", "push", "-q", *(["--force"] if force else []), "origin", f"HEAD:refs/heads/{ref}"]
        must(cmd, self.author_env, self.author)

    def author_git(self, *args):
        return must(["git", *args], self.author_env, self.author)

    # -- the machine's side
    def head(self):
        return must(["git", "rev-parse", "HEAD"], self.env, self.source)

    def origin_main(self):
        return must(["git", "rev-parse", "refs/remotes/origin/main"], self.env, self.source)

    def remote_main(self):
        return must(["git", "--git-dir", str(self.remote), "rev-parse", "main"], self.env)

    def sync(self):
        """Bring the source to the remote's main, as an earlier verified update would."""
        must(["git", "fetch", "-q", "origin"], self.env, self.source)
        must(["git", "merge", "-q", "--ff-only", "origin/main"], self.env, self.source)

    def signature(self, rev):
        return must(
            ["git", "-c", f"gpg.ssh.allowedSignersFile={self.signers}", "log", "-1", "--format=%G? %GS", rev],
            self.env,
            self.source,
        )

    def calls(self):
        if not self.log.exists():
            return []
        return [line.split()[0] for line in self.log.read_text().splitlines() if line.strip()]

    def install(self, name, text):
        """Install `text` as the script `name` in place of its render with the world's key."""
        self.scripts[name] = text
        path = self.home / ".local" / "bin" / name
        path.write_text(text)
        path.chmod(0o755)

    def sk_providers(self):
        """The SSH_SK_PROVIDER of each signature that the world's machine made."""
        if not self.providers.exists():
            return []
        return self.providers.read_text().splitlines()

    def run(self, script, *args, answers="", terminal=True):
        """Run an installed script. With terminal=False, or where no pseudo-terminal opens, the
        answers go to a pipe; in the second case the script that runs is the copy whose terminal
        test is `false` (see answering_copy)."""
        path = self.home / ".local" / "bin" / script
        if terminal and not RUN["pty"]:
            path = answering_copy(self.root, script, self.scripts[script])
        cmd = ["/bin/bash", str(path), *args]
        if not terminal or not RUN["pty"]:
            result = subprocess.run(
                cmd,
                input=answers.replace(EOF, ""),
                capture_output=True,
                text=True,
                env=self.env,
                cwd=self.home,
                timeout=120,
                check=False,
            )
            return result.returncode, result.stdout + result.stderr
        master, slave = os.openpty()
        try:
            proc = subprocess.Popen(
                cmd,
                stdin=slave,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                env=self.env,
                cwd=self.home,
            )
            os.close(slave)
            slave = None
            if answers:
                os.write(master, answers.encode())
            out, _ = proc.communicate(timeout=120)
        finally:
            os.close(master)
            if slave is not None:
                os.close(slave)
        return proc.returncode, out.decode(errors="replace")


def pty_available():
    try:
        master, slave = os.openpty()
    except OSError:
        return False
    os.close(master)
    os.close(slave)
    return True


def answering_copy(root, script, text):
    """The rendered script with its terminal test replaced by `false`, for a run whose answers
    come on a pipe because no pseudo-terminal opens (Claude Code's sandbox refuses one). Clause 6
    always runs the script itself."""
    if text.count(TERMINAL_TEST) != 1:
        raise RuntimeError(f"{script}: the terminal test {TERMINAL_TEST!r} is not there once")
    path = root / "answering" / script
    path.parent.mkdir(exist_ok=True)
    path.write_text(text.replace(TERMINAL_TEST, "if false; then"))
    return path


def stopped(world, label, run, commit, head):
    """The stop of clauses 1-4: exit non-zero, the commit named, no chezmoi call, HEAD kept.
    `run` is the (exit status, output) of the script's run."""
    code, out = run
    check(code != 0, f"{label}: exit {code}, non-zero")
    check(commit in out, f"{label}: the output names {commit[:7]}")
    check(world.calls() == [], f"{label}: no chezmoi call (log {world.calls()})")
    check(world.head() == head, f"{label}: HEAD of the source unchanged")


# ---------------------------------------------------------------- dotfiles-update ----


def clause_1():
    print("\n== 1: an unsigned commit on main")
    w = World("c1")
    head = w.head()
    bad = w.commit("unsigned")
    w.push()
    stopped(w, "unsigned", w.run("dotfiles-update", answers="y\n"), bad, head)


def clause_2():
    print("\n== 2: a commit signed by a key that allowed_signers does not list")
    w = World("c2")
    head = w.head()
    bad = w.commit("signed by other", key="other")
    w.push()
    check("\ngpgsig " in w.author_git("cat-file", "commit", bad), "the commit carries a signature")
    stopped(w, "other key", w.run("dotfiles-update", answers="y\n"), bad, head)


# A stand-in for gpg or gpgsm that the host's git config names: it signs anything, and it reports
# every signature good, from a key at ultimate trust, as a keyring that trusts the key would.
FAKE_GPG = """#!/bin/sh
mode=verify
for arg; do [ "$arg" = -bsau ] && mode=sign; done
cat >/dev/null
if [ "$mode" = sign ]; then
    echo '[GNUPG:] SIG_CREATED D 22 8 00 1700000000 0123456789ABCDEF0123456789ABCDEF01234567' >&2
    printf -- '-----BEGIN HEADER-----\\n\\nZmFrZQ==\\n-----END HEADER-----\\n'
    exit 0
fi
echo '[GNUPG:] NEWSIG'
echo '[GNUPG:] GOODSIG 0123456789ABCDEF Eve <eve@test>'
echo '[GNUPG:] VALIDSIG 0123456789ABCDEF0123456789ABCDEF01234567 2026-10-15 1700000000 0 4 0 22 8 00' \\
    0123456789ABCDEF0123456789ABCDEF01234567
echo '[GNUPG:] TRUST_ULTIMATE 0 pgp'
"""


def clause_2_backends():
    print("\n== 2: a good OpenPGP or X.509 signature by a key that the host's keyring trusts")
    for label, fmt, header in (("OpenPGP", "openpgp", "PGP SIGNATURE"), ("X.509", "x509", "SIGNED MESSAGE")):
        w = World(f"c2-{fmt}")
        fake = w.root / f"fake-{fmt}"
        fake.write_text(FAKE_GPG.replace("HEADER", header))
        fake.chmod(0o755)
        with (w.home / ".gitconfig").open("a") as handle:
            if fmt == "openpgp":
                handle.write(f"[gpg]\n\tprogram = {fake}\n")
            handle.write(f'[gpg "{fmt}"]\n\tprogram = {fake}\n')
        head = w.head()
        w.author_git(
            "-c",
            f"gpg.format={fmt}",
            "-c",
            f"gpg.{fmt}.program={fake}",
            "-c",
            "user.signingkey=eve@test",
            "commit",
            "-q",
            "--allow-empty",
            "-S",
            "-m",
            f"signed with {label}",
        )
        bad = w.author_git("rev-parse", "HEAD")
        w.push()
        must(["git", "fetch", "-q", "origin"], w.env, w.source)
        check(
            w.signature(bad) == "G Eve <eve@test>",
            f"{label}: the host's git reads the signature as G ({w.signature(bad)!r})",
        )
        stopped(w, label, w.run("dotfiles-update", answers="y\n"), bad, head)


def clause_3():
    print("\n== 3: a signed tip over an unsigned first-parent commit")
    w = World("c3")
    head = w.head()
    bad = w.commit("unsigned below")
    w.commit("signed tip", key="listed")
    w.push()
    stopped(w, "signed tip", w.run("dotfiles-update", answers="y\n"), bad, head)


def clause_4():
    print("\n== 4: a main that is not a fast-forward of HEAD")
    w = World("c4")
    w.commit("second", key="listed")
    w.push()
    w.sync()
    head = w.head()
    w.author_git("reset", "-q", "--hard", "HEAD~1")
    tip = w.commit("rewritten", key="listed")
    w.push(force=True)
    stopped(w, "not a fast-forward", w.run("dotfiles-update", answers="y\n"), tip, head)


def clause_5():
    print("\n== 5: every first-parent commit signed by the listed key")
    for answers, label, applies in (
        ("y\n", "y", True),
        ("n\n", "n", False),
        ("\n", "an empty line", False),
        (EOF, "end of input", False),
        ("yes\n", "yes", False),
    ):
        w = World("c5")
        w.commit("one", key="listed")
        tip = w.commit("two", key="listed")
        w.push()
        code, _ = w.run("dotfiles-update", answers=answers)
        want = ["diff", "apply"] if applies else ["diff"]
        check(code == 0, f"answer {label}: exit {code}, 0")
        check(w.calls() == want, f"answer {label}: chezmoi calls {w.calls()}, expected {want}")
        check(w.head() == tip, f"answer {label}: HEAD is origin/main {tip[:7]}")

    w = World("c5-merge")
    w.author_git("switch", "-q", "-c", "topic")
    w.commit("unsigned branch commit")
    w.author_git("switch", "-q", "main")
    w.author_git(
        "-c",
        f"user.signingkey={KEYS['listed']}",
        "merge",
        "-q",
        "--no-ff",
        "-S",
        "-m",
        "signed merge",
        "topic",
    )
    tip = w.author_git("rev-parse", "HEAD")
    w.push()
    code, _ = w.run("dotfiles-update", answers="y\n")
    check(
        code == 0 and w.calls() == ["diff", "apply"] and w.head() == tip,
        f"a signed --no-ff merge of an unsigned branch commit is applied (exit {code}, calls {w.calls()})",
    )

    w = World("c5-trust")
    with (w.home / ".gitconfig").open("a") as handle:
        handle.write("[gpg]\n\tminTrustLevel = ultimate\n")
    tip = w.commit("signed", key="listed")
    w.push()
    code, _ = w.run("dotfiles-update", answers="y\n")
    check(
        code == 0 and w.calls() == ["diff", "apply"] and w.head() == tip,
        "the check reads %G?, not git verify-commit's status: gpg.minTrustLevel = ultimate "
        f"changes nothing (exit {code}, calls {w.calls()})",
    )

    w = World("c5-showsignature")
    with (w.home / ".gitconfig").open("a") as handle:
        handle.write("[log]\n\tshowSignature = true\n")
    tip = w.commit("signed", key="listed")
    w.push()
    code, _ = w.run("dotfiles-update", answers="y\n")
    check(
        code == 0 and w.calls() == ["diff", "apply"] and w.head() == tip,
        f"a gitconfig with log.showSignature = true changes nothing (exit {code}, calls {w.calls()})",
    )


def clause_6():
    print("\n== 6: standard input not a terminal")
    w = World("c6")
    head, before = w.head(), w.origin_main()
    w.commit("signed", key="listed")
    w.push()
    code, _ = w.run("dotfiles-update", answers="y\n", terminal=False)
    check(code != 0, f"exit {code}, non-zero")
    check(w.origin_main() == before, "origin/main of the source did not move: no git fetch ran")
    check(w.calls() == [] and w.head() == head, "no chezmoi call, HEAD unchanged")


def clause_7():
    print("\n== 7: the applied allowed_signers, never the incoming one")
    both = signer_line(KEYS["listed"]) + signer_line(KEYS["other"])
    w = World("c7-two")
    head = w.head()
    w.commit("add the other key", key="listed", files={SIGNERS_SOURCE: both})
    bad = w.commit("signed by the other key", key="other")
    w.push()
    applied = w.signers.read_text()
    stopped(w, "two commits", w.run("dotfiles-update", answers="y\n"), bad, head)
    check(w.signers.read_text() == applied, "the applied allowed_signers is unchanged")

    w = World("c7-one")
    head = w.head()
    bad = w.commit("add and sign with the other key", key="other", files={SIGNERS_SOURCE: both})
    w.push()
    stopped(w, "one commit", w.run("dotfiles-update", answers="y\n"), bad, head)


def update_edges():
    print("\n== dotfiles-update: the decided edges")
    w = World("edge-fetch")
    head = w.head()
    must(["git", "remote", "set-url", "origin", str(w.root / "missing.git")], w.env, w.source)
    code, out = w.run("dotfiles-update", answers="y\n")
    check(
        code != 0 and w.calls() == [] and w.head() == head,
        f"a fetch that fails: exit {code}, no chezmoi call, HEAD unchanged",
    )

    w = World("edge-nothing")
    code, out = w.run("dotfiles-update", answers="y\n")
    check(
        code == 0 and "nothing new" in out and w.calls() == [],
        f"HEAD equal to origin/main: exit {code}, 'nothing new', no chezmoi call",
    )

    for label, content in (("missing", None), ("empty", ""), ("comment-only", "# no key here\n\n")):
        w = World(f"edge-signers-{label}")
        head = w.head()
        w.commit("signed", key="listed")
        w.push()
        if content is None:
            w.signers.unlink()
        else:
            w.signers.write_text(content)
        code, out = w.run("dotfiles-update", answers="y\n")
        check(
            code != 0
            and "is missing or lists no key" in out
            and "has no good signature" not in out
            and w.calls() == []
            and w.head() == head,
            f"a {label} allowed_signers stops before the check: exit {code}, the guard's "
            "message and no commit's, no chezmoi call, HEAD unchanged",
        )

    # The remote's main moves to an unsigned commit right after the script's fetch: the script
    # merges the commit it checked, never a ref that it reads or fetches again.
    w = World("edge-race")
    tip = w.commit("signed", key="listed")
    w.push()
    late = w.commit("unsigned, after the fetch")
    w.push("late")
    marker = w.root / "race-fired"
    hook = w.source / ".git" / "hooks" / "reference-transaction"
    hook.write_text(
        "#!/bin/sh\n"
        '[ "$1" = committed ] || exit 0\n'
        f'[ -e "{marker}" ] && exit 0\n'
        "grep -q ' refs/remotes/origin/main$' || exit 0\n"
        f'touch "{marker}"\n'
        f'git --git-dir="{w.remote}" update-ref refs/heads/main {late}\n'
    )
    hook.chmod(0o755)
    code, out = w.run("dotfiles-update", answers="y\n")
    check(
        marker.exists() and w.remote_main() == late,
        "the race: the remote's main moved to the unsigned commit after the fetch",
    )
    check(
        code == 0 and w.head() == tip and w.calls() == ["diff", "apply"],
        f"the race: HEAD is the checked commit {tip[:7]}, not {late[:7]} (exit {code}, calls {w.calls()})",
    )


# ---------------------------------------------------------------- dotfiles-merge ----


def merge_world(name, signingkey="listed", sk_provider="", *, literal=False):
    """A world with a branch `topic` on the remote: one unsigned commit that changes dot_zshrc."""
    w = World(name, signingkey, sk_provider, literal=literal)
    w.author_git("switch", "-q", "-c", "topic")
    topic = w.commit("topic change", files={"dot_zshrc": "# zshrc\n# topic change\n"})
    w.push("topic")
    w.author_git("switch", "-q", "main")
    return w, topic


def merge_kept(w, label, code, before, *, want_zero=False):
    """No merge, no push, no chezmoi call: `before` is the (HEAD, the remote's main) before the run."""
    head, main = before
    if want_zero:
        check(code == 0, f"{label}: exit {code}, 0")
    else:
        check(code != 0, f"{label}: exit {code}, non-zero")
    check(w.head() == head, f"{label}: no merge, HEAD unchanged")
    check(w.remote_main() == main, f"{label}: no push, the remote's main unchanged")
    check(w.calls() == [], f"{label}: no chezmoi call")
    check(not (w.source / ".git" / "MERGE_HEAD").exists(), f"{label}: no merge in progress")


def clause_11():
    print("\n== 11: dotfiles-merge <branch>")
    w, topic = merge_world("c11-tty")
    head, main = w.head(), w.remote_main()
    code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n", terminal=False)
    merge_kept(w, "no terminal", code, (head, main))

    for label, files in (
        ("a modified file", {"dot_zshrc": "# local edit\n"}),
        ("an untracked file", {"untracked": "x\n"}),
    ):
        w, topic = merge_world("c11-dirty")
        for path, text in files.items():
            (w.source / path).write_text(text)
        head, main = w.head(), w.remote_main()
        code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
        merge_kept(w, f"local changes, {label}", code, (head, main))

    w, topic = merge_world("c11-behind")
    head = w.head()
    w.commit("main moved", key="listed")
    w.push()
    main = w.remote_main()
    code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
    merge_kept(w, "HEAD behind origin/main", code, (head, main))

    w, topic = merge_world("c11-ahead")
    main = w.remote_main()
    w.commit("local commit", cwd=w.source)
    head = w.head()
    code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
    merge_kept(w, "HEAD ahead of origin/main", code, (head, main))

    w, topic = merge_world("c11-detached")
    must(["git", "switch", "-q", "--detach", "origin/main"], w.env, w.source)
    head, main = w.head(), w.remote_main()
    code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
    merge_kept(w, "a detached HEAD at origin/main", code, (head, main))

    w, topic = merge_world("c11-yes")
    base = w.head()
    code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
    check(code == 0, f"y: exit {code}, 0")
    check(
        "topic change" in out and "+# topic change" in out,
        "y: the log and the diff of the branch are printed",
    )
    check(
        f"dotfiles-merge: {KEYS['listed']} now signs the merge of origin/topic ({topic[:7]}) "
        "into main." in out,
        "y: the line before the signature names the key, the branch and its commit",
    )
    merge = w.head()
    parents = must(["git", "rev-list", "--parents", "-n", "1", merge], w.env, w.source).split()[1:]
    check(parents == [base, topic], f"y: a --no-ff merge of {topic[:7]} on {base[:7]}")
    check(
        w.signature(merge) == f"G {PRINCIPAL}",
        f"y: %G? of the merge is G for the listed key ({w.signature(merge)!r})",
    )
    check(w.remote_main() == merge, "y: the remote's main is the merge")
    check(w.calls() == ["diff", "apply"], f"y, y: chezmoi calls {w.calls()}, expected diff, apply")

    w, topic = merge_world("c11-yes-no")
    code, out = w.run("dotfiles-merge", "topic", answers="y\nn\n")
    check(
        code == 0 and w.remote_main() == w.head() and w.calls() == ["diff"],
        f"y, n: merged and pushed, chezmoi diff only (exit {code}, calls {w.calls()})",
    )

    for answers, label in (("n\n", "n"), ("\n", "an empty line"), (EOF, "end of input")):
        w, topic = merge_world("c11-no")
        head, main = w.head(), w.remote_main()
        code, out = w.run("dotfiles-merge", "topic", answers=answers)
        merge_kept(w, f"answer {label}", code, (head, main), want_zero=True)


def merge_edges():
    print("\n== dotfiles-merge: the decided edges")
    w, _ = merge_world("medge-missing")
    head, main = w.head(), w.remote_main()
    code, out = w.run("dotfiles-merge", "no-such-branch", answers="y\ny\n")
    merge_kept(w, "a branch the remote lacks", code, (head, main))
    check("[y/N]" not in out, "a branch the remote lacks: no question is asked")

    w, _ = merge_world("medge-deleted")
    must(["git", "fetch", "-q", "origin"], w.env, w.source)
    w.author_git("push", "-q", "origin", "--delete", "topic")
    head, main = w.head(), w.remote_main()
    code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
    merge_kept(w, "a branch the remote deleted after the source fetched it", code, (head, main))
    check("[y/N]" not in out, "a branch the remote deleted: no question is asked")

    w, _ = merge_world("medge-contained")
    w.author_git("merge", "-q", "--ff-only", "topic")
    w.push()
    w.sync()
    head, main = w.head(), w.remote_main()
    code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
    merge_kept(w, "a branch main contains", code, (head, main), want_zero=True)
    check("nothing to merge" in out, "a branch main contains: 'nothing to merge'")

    w, _ = merge_world("medge-conflict")
    w.commit("main changes dot_zshrc", key="listed", files={"dot_zshrc": "# zshrc\n# main\n"})
    w.push()
    w.sync()
    head, main = w.head(), w.remote_main()
    code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
    merge_kept(w, "a conflict", code, (head, main))
    check(
        must(["git", "status", "--porcelain"], w.env, w.source) == "",
        "a conflict: the merge is aborted, the work tree is clean",
    )

    for label, key in (
        ("a signing key that does not exist", "missing-key"),
        ("a signing key that allowed_signers does not list", "other"),
    ):
        w, _ = merge_world("medge-sign", signingkey=key)
        head, main = w.head(), w.remote_main()
        code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
        merge_kept(w, label, code, (head, main))
        check(
            must(["git", "status", "--porcelain"], w.env, w.source) == "", f"{label}: the work tree is clean"
        )

    w, _ = merge_world("medge-refused")
    hook = w.remote / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'refused by the test' >&2\nexit 1\n")
    hook.chmod(0o755)
    main = w.remote_main()
    code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
    merge = w.head()
    check(code != 0, f"a refused push: exit {code}, non-zero")
    check(w.remote_main() == main, "a refused push: the remote's main unchanged")
    check(merge != main and merge in out, f"a refused push: the local merge {merge[:7]} stays, named")
    check(w.calls() == [], "a refused push: no chezmoi call")


def clause_13():
    print("\n== 13: the signing key and SSH_SK_PROVIDER from the host data")
    # An empty signing_key, and a host entry with no signing_key at all.
    empty, _ = merge_world("c13-no-key", signingkey="", literal=True)
    absent, _ = merge_world("c13-absent-key")
    absent.install("dotfiles-merge", render(MERGE, TEMPLATE_HOST, source=source_without("signing_key")))
    for label, w in (("an empty signing_key", empty), ("no signing_key in the host entry", absent)):
        head, main, origin = w.head(), w.remote_main(), w.origin_main()
        code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
        merge_kept(w, label, code, (head, main))
        lines = out.strip().splitlines()
        check(
            len(lines) == 1 and "signing_key" in lines[0],
            f"{label}: one line that names signing_key ({lines})",
        )
        fetched = (
            subprocess.run(
                ["git", "rev-parse", "--verify", "--quiet", "refs/remotes/origin/topic"],  # noqa: S607 -- git runs from PATH
                capture_output=True,
                env=w.env,
                cwd=w.source,
                check=False,
                timeout=60,
            ).returncode
            == 0
        )
        check(w.origin_main() == origin and not fetched, f"{label}: it stops before the fetch")

    # A signing_key under ~, as the host data writes it: git reads it below HOME.
    w, _ = merge_world("c13-tilde", signingkey="~/.ssh/signing", literal=True)
    (w.home / ".ssh").mkdir()
    shutil.copy(f"{KEYS['listed']}.pub", w.home / ".ssh" / "signing.pub")
    # The private key has mode 0600 from its first byte, as ssh-keygen writes it.
    key = os.open(w.home / ".ssh" / "signing", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(key, "wb") as f:
        f.write(pathlib.Path(KEYS["listed"]).read_bytes())
    code, out = w.run("dotfiles-merge", "topic", answers="y\nn\n")
    check(
        code == 0 and w.signature(w.head()) == f"G {PRINCIPAL}" and w.remote_main() == w.head(),
        f"a signing_key under ~: the merge is signed by the listed key and pushed (exit {code})",
    )

    for provider, logged in (("", UNSET), (str(RUN["root"] / "no-such-provider.so"), None)):
        w, _ = merge_world("c13-provider", sk_provider=provider)
        code, out = w.run("dotfiles-merge", "topic", answers="y\nn\n")
        want = logged or provider
        label = f"sk_provider {provider!r}"
        check(
            code == 0 and w.signature(w.head()) == f"G {PRINCIPAL}",
            f"{label}: the merge is signed (exit {code})",
        )
        check(
            w.sk_providers() == [want],
            f"{label}: SSH_SK_PROVIDER of the signature is {want!r} ({w.sk_providers()})",
        )

    # A host entry with no sk_provider at all signs as an empty one does.
    w, _ = merge_world("c13-absent-provider")
    w.install(
        "dotfiles-merge",
        render(
            MERGE, TEMPLATE_HOST, {"signing_key": str(KEYS["listed"])}, source=source_without("sk_provider")
        ),
    )
    code, out = w.run("dotfiles-merge", "topic", answers="y\nn\n")
    check(
        code == 0 and w.signature(w.head()) == f"G {PRINCIPAL}" and w.sk_providers() == [UNSET],
        f"no sk_provider in the host entry: the merge is signed, SSH_SK_PROVIDER unset "
        f"(exit {code}, {w.sk_providers()})",
    )
    # A value with quotes, $ and a command substitution reaches the script as text.
    value = "~/.ssh/key\"$(touch pwned)'`touch pwned`"
    text = render(MERGE, TEMPLATE_HOST, signing_data(value, value))
    probe = scratch("quoting")
    path = probe / "lines.sh"
    path.write_text(
        "".join(
            line + "\n" for line in text.splitlines() if line.startswith(("SIGNING_KEY=", "SK_PROVIDER="))
        )
        + 'printf "%s\\n" "$SIGNING_KEY" "$SK_PROVIDER"\n'
    )
    result = subprocess.run(
        ["/bin/bash", str(path)], capture_output=True, text=True, cwd=probe, check=False, timeout=60
    )
    check(
        result.stdout == f"{value}\n{value}\n" and not (probe / "pwned").exists(),
        f"signing_key and sk_provider with quotes and $( ): the script reads them as text "
        f"({result.stdout!r}, {result.stderr.strip()!r})",
    )


def merge_touchid():
    print("\n== dotfiles-merge: Touch ID check for /usr/lib/ssh-keychain.dylib")
    keychain = "/usr/lib/ssh-keychain.dylib"

    def stub_osascript(world, output, log_path=None):
        stub = world.bindir / "osascript"
        log_line = f'echo called >> "{log_path}"\n' if log_path is not None else ""
        stub.write_text(f"#!/bin/sh\n{log_line}printf '%s\\n' '{output}'\n")
        stub.chmod(0o755)

    # LocalAuthentication refusal (e.g. closed clamshell mode) stops before git fetch.
    w, _ = merge_world("touchid-clamshell", sk_provider=keychain)
    stub_osascript(
        w,
        "com.apple.LocalAuthentication:-4:Touch ID is not available in closed clamshell mode.",
    )
    head, main, origin = w.head(), w.remote_main(), w.origin_main()
    code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
    merge_kept(w, "Touch ID unavailable (clamshell)", code, (head, main))
    check(
        "Touch ID is not available (Touch ID is not available in closed clamshell mode.)" in out
        and "Nothing is merged." in out,
        f"Touch ID unavailable: output names the LocalAuthentication reason ({out.strip()!r})",
    )
    fetched = (
        subprocess.run(
            [shutil.which("git") or "git", "rev-parse", "--verify", "--quiet", "refs/remotes/origin/topic"],
            capture_output=True,
            env=w.env,
            cwd=w.source,
            check=False,
            timeout=60,
        ).returncode
        == 0
    )
    check(w.origin_main() == origin and not fetched, "Touch ID unavailable: it stops before the fetch")

    # Both ok and non-LocalAuthentication errors (e.g. sandboxed XPC) proceed to sign.
    for label, reply in (
        ("Touch ID available", "ok"),
        ("non-LocalAuthentication osascript error", "NSCocoaErrorDomain:4099:Connection invalid"),
    ):
        w, _ = merge_world("touchid-pass", sk_provider=keychain)
        stub_osascript(w, reply)
        code, _ = w.run("dotfiles-merge", "topic", answers="y\nn\n")
        check(
            code == 0 and w.signature(w.head()) == f"G {PRINCIPAL}" and w.sk_providers() == [keychain],
            f"{label}: the merge is signed with {keychain} (exit {code}, {w.sk_providers()})",
        )

    # A failed signature check with /usr/lib/ssh-keychain.dylib explains the empty-signature cause.
    w, _ = merge_world("touchid-bad-sig", signingkey="other", sk_provider=keychain)
    stub_osascript(w, "ok")
    head, main = w.head(), w.remote_main()
    code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
    merge_kept(w, "bad signature with ssh-keychain.dylib", code, (head, main))
    check(
        "/usr/lib/ssh-keychain.dylib writes an empty signature" in out,
        f"bad signature with ssh-keychain.dylib: explains empty signature ({out.strip()!r})",
    )

    # Another provider never runs osascript and prints no ssh-keychain.dylib hint on failure.
    w, _ = merge_world(
        "touchid-other-provider",
        signingkey="other",
        sk_provider=str(RUN["root"] / "no-such-provider.so"),
    )
    called = w.root / "osascript.log"
    stub_osascript(
        w,
        "com.apple.LocalAuthentication:-4:Touch ID is not available in closed clamshell mode.",
        log_path=called,
    )
    head, main = w.head(), w.remote_main()
    code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
    merge_kept(w, "bad signature with another provider", code, (head, main))
    check(not called.exists(), "another sk_provider: osascript is not called")
    check(
        "/usr/lib/ssh-keychain.dylib writes an empty signature" not in out,
        "another sk_provider: no ssh-keychain.dylib hint on signature failure",
    )


def clause_14():
    print("\n== 14: the signing settings of git, .chezmoitemplates/gitconfig-signing")
    key = "~/.ssh/the-signing-key"
    for host, entry, want_key in (
        (TEMPLATE_HOST, signing_data(key), key),
        ("test-other", {"os": "linux", "signing_key": key}, None),
    ):
        path = scratch("gitconfig") / "gitconfig"
        path.write_text(render(SIGNING, host, entry))

        def get(name):
            result = subprocess.run(
                ["git", "config", "--file", str(path), "--get", name],  # noqa: S607 -- git runs from PATH
                capture_output=True,
                text=True,
                check=False,
                timeout=60,
            )
            return result.stdout.strip() if result.returncode == 0 else None

        check(
            get("gpg.format") == "ssh"
            and get("gpg.ssh.allowedSignersFile") == "~/.config/git/allowed_signers",
            f"{host}: gpg.format ssh and the applied allowed_signers",
        )
        check(
            get("user.signingkey") == want_key,
            f"{host}: user.signingkey is {want_key!r} ({get('user.signingkey')!r})",
        )


def clause_15():
    print("\n== 15: .chezmoiignore")
    ignore = SOURCE / ".chezmoiignore"
    local = SOURCE / ".chezmoitemplates" / "chezmoiignore.local"
    check(
        ignore.read_text().rstrip("\n").endswith('{{ template "chezmoiignore.local" . }}'),
        ".chezmoiignore ends with the template chezmoiignore.local",
    )
    for host, entry in ((TEMPLATE_HOST, None), ("test-other", {"os": "linux"})):
        lines = render(ignore, host, entry).splitlines()
        own = render(local, host, entry).splitlines()
        check(
            all(name in lines for name in ("kit.toml", "tests", "tests/**")),
            f"{host}: kit.toml and tests reach no machine",
        )
        merge = ".local/bin/dotfiles-merge" in lines
        check(
            merge == (host != TEMPLATE_HOST),
            f"{host}: .local/bin/dotfiles-merge is {'ignored' if merge else 'applied'}",
        )
        check(
            lines[len(lines) - len(own) :] == own,
            f"{host}: the lines of chezmoiignore.local end it ({len(own)} lines)",
        )


# ---------------------------------------------------------------- a review cut short ----

QUIT_PAGER = "head -n 1 >/dev/null\n"  # reads one line, then quits
READ_PAGER = "cat >/dev/null\n"  # reads to the end
# Quits after the first line of the stub's large `chezmoi diff`, and reads any other review to
# its end.
BIG_PAGER = 'IFS= read -r line\n[ "$line" = big ] && exit 0\ncat >/dev/null\n'
BIG = 200_000  # the bytes of a large review: more than the 64 KB of a pipe's buffer
QUIT_LINE = 'echo "$name: you quit the review early; $stop" >&2\n'
APPLY_HINT = "Run chezmoi diff, read it to its end, then run chezmoi apply."
# Copies the file argv[1] to standard output with SIGPIPE at its default, so that a broken pipe
# kills it: the shell sees 141, as it does for chezmoi, a Go program.
SIGPIPE_WRITER = (
    "import shutil, signal, sys; signal.signal(signal.SIGPIPE, signal.SIG_DFL); "
    'shutil.copyfileobj(open(sys.argv[1], "rb"), sys.stdout.buffer)'
)


def use_pager(w, name, body):
    path = w.root / name
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(0o755)
    w.env["GIT_PAGER"] = str(path)


def big_chezmoi_diff(w, status=None):
    """The chezmoi stub, whose `diff` writes BIG bytes that start with the line `big`; a broken
    pipe ends it with 141, as it ends chezmoi. The writer is SIGPIPE_WRITER, not `cat`: the `cat`
    of uutils, the coreutils of Ubuntu 26.04, ignores SIGPIPE and does not exit 141 on a broken
    pipe. With `status`, `diff` writes one line and exits with it."""
    big = w.root / "big-diff"
    big.write_text("big\n" + ("x" * 79 + "\n") * (BIG // 80))
    writer = f'exec "{sys.executable}" -c \'{SIGPIPE_WRITER}\' "{big}"'
    diff = f"echo big; exit {status}" if status is not None else writer
    (w.bindir / "chezmoi").write_text(
        f'#!/bin/sh\necho "$*" >> "{w.log}"\nif [ "$1" = diff ]; then {diff}; fi\nexit 0\n'
    )


def large_topic(name):
    w, _ = merge_world(name)
    w.author_git("switch", "-q", "topic")
    w.commit("a large change", files={"dot_large": ("z" * 79 + "\n") * (BIG // 80)})
    w.push("topic")
    w.author_git("switch", "-q", "main")
    return w


def no_line(text):
    if text.count(QUIT_LINE) != 1:
        raise RuntimeError(f"the line {QUIT_LINE!r} is not in the script once")
    return text.replace(QUIT_LINE, "")


def no_stop(text):
    stop = QUIT_LINE + "        exit 1\n"
    if text.count(stop) != 1:
        raise RuntimeError(f"the stop {stop!r} is not in the script once")
    return text.replace(stop, QUIT_LINE + "        return 0\n")


def cut_merge_review(mutate):
    w = large_topic("c16-merge")
    use_pager(w, "quit-pager", QUIT_PAGER)
    w.install("dotfiles-merge", mutate(w.scripts["dotfiles-merge"]))
    head, main = w.head(), w.remote_main()
    code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
    line = (
        "dotfiles-merge: you quit the review early; nothing is merged. Run dotfiles merge "
        "topic again and read the review to its end."
    )
    return [
        (code == 1, f"exit {code}, 1"),
        (line in out, f"the line {line!r}"),
        ("[y/N]" not in out, "no question"),
        (w.sk_providers() == [], "no signature"),
        (w.head() == head, "no merge"),
        (w.remote_main() == main, "no push"),
        (w.calls() == [], f"no chezmoi call ({w.calls()})"),
    ]


def cut_merge_apply(mutate):
    w, _ = merge_world("c16-merge-apply")
    use_pager(w, "big-pager", BIG_PAGER)
    big_chezmoi_diff(w)
    w.install("dotfiles-merge", mutate(w.scripts["dotfiles-merge"]))
    main = w.remote_main()
    code, out = w.run("dotfiles-merge", "topic", answers="y\ny\n")
    merge = w.head()
    line = (
        f"dotfiles-merge: you quit the review early; the merge {merge[:7]} is pushed and "
        f"nothing is applied. {APPLY_HINT}"
    )
    return [
        (code == 1, f"exit {code}, 1"),
        (line in out, f"the line {line!r}"),
        (merge != main and w.remote_main() == merge, "the merge is pushed"),
        (out.count("[y/N]") == 1, "the second question is not asked"),
        (w.calls() == ["diff"], f"chezmoi diff only ({w.calls()})"),
    ]


def cut_update(mutate):
    w = World("c16-update")
    tip = w.commit("signed", key="listed")
    w.push()
    use_pager(w, "quit-pager", QUIT_PAGER)
    big_chezmoi_diff(w)
    w.install("dotfiles-update", mutate(w.scripts["dotfiles-update"]))
    code, out = w.run("dotfiles-update", answers="y\n")
    line = (
        f"dotfiles-update: you quit the review early; the source is at {tip[:7]} and nothing "
        f"is applied. {APPLY_HINT}"
    )
    return [
        (code == 1, f"exit {code}, 1"),
        (line in out, f"the line {line!r}"),
        ("[y/N]" not in out, "no question"),
        (w.head() == tip, "HEAD is origin/main"),
        (w.calls() == ["diff"], f"chezmoi diff only ({w.calls()})"),
    ]


def clause_16():
    print("\n== 16: a review cut short")
    cases = (
        ("dotfiles-merge, the log and the diff", cut_merge_review),
        ("dotfiles-merge, chezmoi diff after the push", cut_merge_apply),
        ("dotfiles-update, chezmoi diff", cut_update),
    )
    for label, case in cases:
        for result, message in case(lambda text: text):
            check(result, f"{label}: {message}")
    for label, case in cases:
        for mutant, mutate in (("drops the line", no_line), ("turns the stop into a pass", no_stop)):
            missed = [message for result, message in case(mutate) if not result]
            check(missed != [], f"{label}: a mutant that {mutant} fails the case ({missed})")

    w = large_topic("c16-merge-read")
    use_pager(w, "read-pager", READ_PAGER)
    head, main = w.head(), w.remote_main()
    code, out = w.run("dotfiles-merge", "topic", answers="n\n")
    check(
        code == 0 and "[y/N]" in out and "quit the review" not in out,
        f"dotfiles-merge, a pager that reads to the end: the question is asked (exit {code})",
    )
    merge_kept(
        w, "dotfiles-merge, a pager that reads to the end, answer n", code, (head, main), want_zero=True
    )

    w = World("c16-update-read")
    w.commit("signed", key="listed")
    w.push()
    use_pager(w, "read-pager", READ_PAGER)
    big_chezmoi_diff(w)
    code, out = w.run("dotfiles-update", answers="y\n")
    check(
        code == 0 and w.calls() == ["diff", "apply"] and "quit the review" not in out,
        f"dotfiles-update, a pager that reads to the end: y applies (exit {code}, calls {w.calls()})",
    )

    w = World("c16-update-fails")
    w.commit("signed", key="listed")
    w.push()
    use_pager(w, "quit-pager", QUIT_PAGER)
    big_chezmoi_diff(w, status=3)
    code, out = w.run("dotfiles-update", answers="y\n")
    check(
        code == 3 and w.calls() == ["diff"] and "quit the review" not in out and "[y/N]" not in out,
        f"dotfiles-update, a chezmoi diff that fails: exit {code}, 3, no line, no question",
    )


# ---------------------------------------------------------------- dotfiles-absorb ----

ABSORB_FILES = {
    "dot_plain": "plain\n",
    "dot_tmpl.tmpl": "host {{ .chezmoi.hostname }}\n",
    "dot_both": "both\n",
    "dot_unapplied": "unapplied\n",
}
GITHUB = "https://github.com/owner/dotfiles.git"
GITLAB = "https://gitlab.example.org/me/dotfiles.git"
HELPER_KEY = "fake-absorb-key"  # the password of the test credential helper; no real token
# The variables of glab that would send the password to another host or in clear text.
CALLER_GLAB = (
    "GITLAB_ACCESS_TOKEN",
    "OAUTH_TOKEN",
    "GITLAB_URI",
    "GL_HOST",
    "GITLAB_API_HOST",
    "GITLAB_REPO",
    "GLAB_API_PROTOCOL",
    "API_PROTOCOL",
    "GLAB_SKIP_TLS_VERIFY",
    "SKIP_TLS_VERIFY",
    "GLAB_CA_CERT",
    "CA_CERT",
)
# A stub of gh or glab: it logs its arguments to <name>.log, each ended by a NUL and each call by
# the character RS, and its working directory, GITLAB_HOST and GITLAB_TOKEN (the fake test token,
# compared by the test) to <name>.env, in the world's root, and the name of each variable of
# CALLER_GLAB in its environment to <name>.vars, and whether its GLAB_CONFIG_DIR is unset, an empty
# directory or other, with its path, to <name>.config. It exits 1 on --fill, which needs the local
# branch that absorb deletes (and makes glab push HEAD, which is main). It prints a URL and exits
# 0, or exits 1 when the file <name>.fail is in the root.
REQUEST_STUB = """#!/bin/sh
printf '%s\\0' "$@" >> "{root}/{name}.log"
printf '\\036' >> "{root}/{name}.log"
printf 'cwd=%s host=%s token=%s\\n' "$PWD" "${{GITLAB_HOST-<unset>}}" "${{GITLAB_TOKEN-<unset>}}" \\
    >> "{root}/{name}.env"
env | sed -nE 's/^({vars})=.*/\\1/p' >> "{root}/{name}.vars"
if [ -z "${{GLAB_CONFIG_DIR+x}}" ]; then config=unset
elif [ -d "$GLAB_CONFIG_DIR" ] && [ -z "$(ls -A "$GLAB_CONFIG_DIR")" ]; then config=empty
else config=other; fi
printf '%s %s\\n' "$config" "${{GLAB_CONFIG_DIR-}}" >> "{root}/{name}.config"
for arg in "$@"; do
    case $arg in
        -f | --fill | --fill=*)
            echo "{name}: --fill needs the local branch, which is deleted" >&2
            exit 1
            ;;
    esac
done
if [ -e "{root}/{name}.fail" ]; then
    echo "{name}: could not create the request" >&2
    exit 1
fi
echo "https://example.org/{name}/request/1"
"""


def absorb_world(name):
    """A world whose chezmoi stub logs each call and runs the real chezmoi, with ABSORB_FILES in
    the source and applied to the scratch HOME, and an empty log. Stubs of gh and glab
    (REQUEST_STUB) are on the PATH."""
    w = World(name)
    real = shutil.which("chezmoi")
    (w.bindir / "chezmoi").write_text(f'#!/bin/sh\necho "$*" >> "{w.log}"\nexec "{real}" "$@"\n')
    for tool in ("gh", "glab"):
        (w.bindir / tool).write_text(REQUEST_STUB.format(root=w.root, name=tool, vars="|".join(CALLER_GLAB)))
        (w.bindir / tool).chmod(0o755)
    w.commit("the managed files", key="listed", files=ABSORB_FILES)
    w.push()
    w.sync()
    must(["chezmoi", "--no-tty", "apply"], w.env, w.home)
    w.log.unlink(missing_ok=True)
    return w


def remote_absorbs(w):
    """The absorb/ branches of the remote."""
    refs = must(
        ["git", "--git-dir", str(w.remote), "for-each-ref", "--format=%(refname)", "refs/heads/absorb/"],
        w.env,
    )
    return refs.split()


def local_absorbs(w):
    """The absorb/ branches of the source."""
    return must(["git", "for-each-ref", "--format=%(refname)", "refs/heads/absorb/"], w.env, w.source).split()


def at_remote(w, rev):
    """The text of `rev` in the remote, without its last newline."""
    return must(["git", "--git-dir", str(w.remote), "show", rev], w.env)


def request_log(w, tool):
    """The calls of the stub of gh or glab, each the list of its arguments, and the lines of its
    <tool>.env; both files are then removed."""
    log, env = w.root / f"{tool}.log", w.root / f"{tool}.env"
    calls = log.read_text().split("\x1e")[:-1] if log.exists() else []
    lines = env.read_text().splitlines() if env.exists() else []
    log.unlink(missing_ok=True)
    env.unlink(missing_ok=True)
    return [[call.split("\0")[:-1] for call in calls], lines]


def pushed_message(w, branch):
    """The subject and the body of the commit of `branch` on the remote, the body without its
    last newlines, as the shell's command substitution gives it."""
    git = ["git", "--git-dir", str(w.remote), "log", "-1"]
    subject = must([*git, "--format=%s", f"refs/heads/{branch}"], w.env)
    body = subprocess.run(
        [*git, "--format=%b", f"refs/heads/{branch}"],
        capture_output=True,
        text=True,
        env=w.env,
        timeout=60,
        check=True,
    ).stdout.rstrip("\n")
    return subject, body


def glab_args(project, branch, subject, body):
    """The arguments with which absorb runs glab."""
    return [
        *("mr", "create", "-R", project, "--target-branch", "main", "--source-branch", branch),
        *("--title", subject, "--description", body, "--yes"),
    ]


def shell_words(command, env):
    """The words into which bash parses `command`, a line that absorb prints."""
    script = f"set -- {command}\nprintf '%s\\0' \"$@\""
    result = subprocess.run(
        ["/bin/bash", "-c", script], capture_output=True, text=True, env=env, timeout=60, check=False
    )
    return result.stdout.split("\0")[:-1] if result.returncode == 0 else [f"<bash: {result.stderr.strip()}>"]


def source_kept(w, label, base):
    """The source is main at `base`, with no local change and no absorb/ branch."""
    branch = must(["git", "symbolic-ref", "--short", "HEAD"], w.env, w.source)
    changes = must(["git", "status", "--porcelain", "--untracked-files=all"], w.env, w.source)
    check(
        branch == "main" and w.head() == base and changes == "" and local_absorbs(w) == [],
        f"{label}: the source is main at {base[:7]}, clean, with no absorb/ branch "
        f"({branch} {w.head()[:7]}, {changes!r}, {local_absorbs(w)})",
    )


def clause_17():
    print("\n== 17: dotfiles-absorb")
    w = absorb_world("c17")
    w.commit(
        "source changes",
        key="listed",
        files={"dot_both": "both source\n", "dot_unapplied": "unapplied source\n"},
    )
    w.push()
    w.sync()
    base = w.head()
    (w.home / ".plain").write_text("plain live\n")
    (w.home / ".tmpl").write_text("host live\n")
    (w.home / ".both").write_text("both live\n")
    live = {name: (w.home / name).read_text() for name in (".plain", ".tmpl", ".both", ".unapplied")}
    code, out = w.run("dotfiles-absorb", answers="y\n")
    branches = remote_absorbs(w)
    check(code == 0, f"absorb: exit {code}, 0")
    check(
        len(branches) == 1 and branches[0].startswith(f"refs/heads/absorb/{TEMPLATE_HOST}-"),
        f"absorb: one branch absorb/{TEMPLATE_HOST}-<time> on the remote: {branches}",
    )
    if len(branches) == 1:
        ref = branches[0]
        trees = {path: at_remote(w, f"{ref}:{path}") for path in ABSORB_FILES}
        check(
            trees["dot_plain"] == "plain live",
            f"absorb: the plain file's live edit is on the branch: {trees}",
        )
        check(
            trees["dot_tmpl.tmpl"] == "host {{ .chezmoi.hostname }}"
            and trees["dot_both"] == "both source"
            and trees["dot_unapplied"] == "unapplied source",
            f"absorb: the template, the file changed on both sides and the change not applied stay: {trees}",
        )
        parent = must(["git", "--git-dir", str(w.remote), "rev-parse", f"{ref}^"], w.env)
        verdict = must(["git", "--git-dir", str(w.remote), "log", "-1", "--format=%G?", ref], w.env)
        check(
            parent == base and verdict == "N",
            f"absorb: one unsigned commit on {base[:7]} ({parent[:7]}, {verdict})",
        )
        check(ref.removeprefix("refs/heads/") in out, "absorb: the output names the branch")
    check(w.remote_main() == base, "absorb: the remote's main is unchanged")
    source_kept(w, "absorb", base)
    absorb_output(w, out, live)


def absorb_output(w, out, live):
    """The lines of clause 17's run, the merge request that glab opens with its own login (the
    origin is a local path, not https://), no gh, no chezmoi apply, and the live files unchanged."""
    branch = "".join(ref.removeprefix("refs/heads/") for ref in remote_absorbs(w))
    for line in (
        "merge it with: chezmoi merge ~/.tmpl",
        "merge it with: chezmoi merge ~/.both",
        "not absorbed (chezmoi status  M): ~/.unapplied",
        "https://example.org/glab/request/1",
        f"the merge request of the branch {branch} is open.",
    ):
        check(line in out, f"absorb: the output has {line!r}")
    args, env = request_log(w, "glab")
    subject, body = pushed_message(w, branch)
    want = glab_args(str(w.remote), branch, subject, body)
    check(
        args == [want] and env == [f"cwd={w.source} host=<unset> token=<unset>"],
        f"absorb: glab runs once, {want!r}, in the source, with its own login: {args} {env}",
    )
    check(not any("--fill" in call for call in args), f"absorb: glab gets no --fill: {args}")
    check(
        subject == f"Absorb the live edits of {TEMPLATE_HOST}" and body != "",
        f"absorb: the title and the text are the pushed commit's subject and body: {subject!r} {body!r}",
    )
    check(request_log(w, "gh") == [[], []], "absorb: gh does not run")
    check("apply" not in w.calls(), f"absorb: no chezmoi apply ({w.calls()})")
    check(
        all((w.home / name).read_text() == text for name, text in live.items()),
        "absorb: no live file changes",
    )


def absorb_answers():
    print("\n== 17: dotfiles-absorb, the answers and the runs with no question")
    w = absorb_world("c17-no")
    base = w.head()
    (w.home / ".plain").write_text("plain live\n")
    for answers, label in (("n\n", "n"), ("\n", "an empty line"), (EOF, "the end of input")):
        code, out = w.run("dotfiles-absorb", answers=answers)
        check(
            code == 0
            and "[y/N]" in out
            and "nothing absorbed, nothing pushed" in out
            and remote_absorbs(w) == [],
            f"absorb, {label}: exit {code}, 0, after the question, and nothing pushed",
        )
        source_kept(w, f"absorb, {label}", base)
        check(
            at_remote(w, f"{base}:dot_plain") == "plain"
            and (w.source / "dot_plain").read_text() == "plain\n",
            f"absorb, {label}: the source file is unchanged",
        )

    w = absorb_world("c17-nothing")
    base = w.head()
    code, out = w.run("dotfiles-absorb", answers="y\n")
    check(
        code == 0 and "nothing is absorbed" in out and "[y/N]" not in out,
        f"absorb, no live edit: exit {code}, 0, no question",
    )
    # A live symlink in place of a managed file is not a regular file: not absorbed.
    target = w.root / "elsewhere"
    target.write_text("both live\n")
    (w.home / ".both").unlink()
    (w.home / ".both").symlink_to(target)
    code, out = w.run("dotfiles-absorb", answers="y\n")
    check(
        code == 0 and "not absorbed (chezmoi status MM): ~/.both" in out and "[y/N]" not in out,
        f"absorb, a live symlink: exit {code}, 0, not absorbed, no question",
    )
    (w.home / ".both").unlink()
    (w.home / ".both").write_text("both\n")
    (w.home / ".tmpl").write_text("host live\n")
    code, out = w.run("dotfiles-absorb", answers="y\n")
    check(
        code == 0 and "chezmoi merge ~/.tmpl" in out and "[y/N]" not in out and remote_absorbs(w) == [],
        f"absorb, a template's live edit only: exit {code}, 0, listed, no question, nothing pushed",
    )
    source_kept(w, "absorb, a template's live edit only", base)

    # The template merged by hand, as chezmoi merge writes it, and an origin on github.com that
    # git rewrites to the scratch remote. The gitconfig asks to sign every commit, with no key:
    # the commit of dotfiles-absorb passes only unsigned.
    (w.source / "dot_tmpl.tmpl").write_text("host live\n")
    with (w.home / ".gitconfig").open("a") as handle:
        handle.write(f'[url "{w.remote}"]\n\tinsteadOf = {GITHUB}\n[commit]\n\tgpgsign = true\n')
    must(["git", "remote", "set-url", "origin", GITHUB], w.env, w.source)
    code, out = w.run("dotfiles-absorb", answers="y\n")
    branches = remote_absorbs(w)
    check(
        code == 0 and len(branches) == 1, f"absorb, a merged template: exit {code}, 0, one branch {branches}"
    )
    if len(branches) == 1:
        check(
            at_remote(w, f"{branches[0]}:dot_tmpl.tmpl") == "host live",
            "absorb, a merged template: the source's change is committed",
        )
    check("~/.tmpl" not in out, "absorb, a merged template: the output has no ~/.tmpl")
    branch = "".join(ref.removeprefix("refs/heads/") for ref in branches)
    args, env = request_log(w, "gh")
    subject, body = pushed_message(w, branch)
    want = [
        *("pr", "create", "-R", "github.com/owner/dotfiles", "--base", "main", "--head", branch),
        *("--title", subject, "--body", body),
    ]
    check(
        args == [want] and len(env) == 1 and f"the pull request of the branch {branch} is open." in out,
        f"absorb, an origin on github.com: gh runs once, {want!r}, and the line: {args}",
    )
    check(
        not any("--fill" in call for call in args)
        and subject.startswith("Absorb the live edits of ")
        and body,
        f"absorb, an origin on github.com: no --fill, the commit's subject and body: {args}",
    )
    check(request_log(w, "glab") == [[], []], "absorb, an origin on github.com: glab does not run")
    source_kept(w, "absorb, a merged template", base)


# A commit-msg hook of the source: with ABSORB_SUBJECT in the environment, it makes that the
# subject of the commit, and keeps the body.
SUBJECT_HOOK = """#!/bin/sh
[ -n "${ABSORB_SUBJECT-}" ] || exit 0
{ printf '%s\\n' "$ABSORB_SUBJECT"; sed 1d "$1"; } > "$1.new" && mv "$1.new" "$1"
"""


def absorb(name, label, password, *, fail=False, origin=GITLAB, **caller):
    """In a new absorb_world with a live edit of .plain, the origin `origin` (by default an
    https:// origin on a GitLab host) that git rewrites to the scratch remote, and the source's
    own credential helper, which gives `password` (none when empty): run dotfiles-absorb,
    answer y, and return the world, the output, the pushed branch and the log of the tool that
    opens the request, gh for GITHUB and glab otherwise; the other tool must not run. With
    `fail`, that tool exits 1, and absorb must exit 1; otherwise 0. `caller` holds variables
    that the caller exports; ABSORB_SUBJECT among them is the subject of absorb's commit
    (SUBJECT_HOOK)."""
    tool, other = ("gh", "glab") if origin == GITHUB else ("glab", "gh")
    want_code = 1 if fail else 0
    w = absorb_world(name)
    w.env.update(caller)
    base = w.head()
    must(["git", "config", f"url.{w.remote.as_uri()}.insteadOf", origin], w.env, w.source)
    must(["git", "remote", "set-url", "origin", origin], w.env, w.source)
    lines = "echo username=oauth2" + (f" && echo password={password}" if password else "")
    helper = f'!f() {{ test "$1" = get && {lines}; }}; f'
    must(["git", "config", "credential.helper", helper], w.env, w.source)
    hook = w.source / ".git" / "hooks" / "commit-msg"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(SUBJECT_HOOK)
    hook.chmod(0o755)
    if fail:
        (w.root / f"{tool}.fail").write_text("")
    (w.home / ".plain").write_text("plain live\n")
    code, out = w.run("dotfiles-absorb", answers="y\n")
    branches = remote_absorbs(w)
    check(
        code == want_code and len(branches) == 1,
        f"absorb, {label}: exit {code}, {want_code}, one branch on the remote {branches}",
    )
    source_kept(w, f"absorb, {label}", base)
    check(request_log(w, other) == [[], []], f"absorb, {label}: {other} does not run")
    branch = "".join(ref.removeprefix("refs/heads/") for ref in branches)
    return w, out, branch, request_log(w, tool)


def absorb_requests():
    print("\n== 17: dotfiles-absorb, the merge request on an https:// origin")

    label = "the source's credential gives a password"
    w, out, branch, (args, env) = absorb("c17-gitlab", label, HELPER_KEY)
    want = glab_args(GITLAB, branch, *pushed_message(w, branch))
    check(
        args == [want] and env == [f"cwd={w.source} host=gitlab.example.org token={HELPER_KEY}"],
        f"absorb, {label}: glab runs once, {want!r}, in the source, with the password as "
        f"GITLAB_TOKEN and the host as GITLAB_HOST: {args} {env}",
    )
    check(
        f"the merge request of the branch {branch} is open." in out and HELPER_KEY not in out,
        f"absorb, {label}: the line, and the password is in no output",
    )

    # A caller that exports the other token, host, protocol and TLS variables of glab, and a
    # GLAB_CONFIG_DIR whose configuration could name another API host: glab gets the password and
    # the origin's host, none of the variables, and a new empty configuration directory that is
    # gone after the run.
    label = "the caller exports glab's variables"
    caller_config = scratch("c17-caller-glab")
    (caller_config / "config.yml").write_text("hosts: {}\n")
    caller = dict.fromkeys(CALLER_GLAB, "elsewhere.example.net") | {"GLAB_CONFIG_DIR": str(caller_config)}
    w, out, branch, (args, env) = absorb("c17-gitlab-caller", label, HELPER_KEY, **caller)
    reached = (w.root / "glab.vars").read_text().split() if (w.root / "glab.vars").exists() else []
    config = (w.root / "glab.config").read_text().split() if (w.root / "glab.config").exists() else []
    check(
        len(args) == 1
        and env == [f"cwd={w.source} host=gitlab.example.org token={HELPER_KEY}"]
        and reached == [],
        f"absorb, {label}: glab runs once with the password and the host, and none of them: {env} {reached}",
    )
    check(
        len(config) == 2
        and config[0] == "empty"
        and config[1] != str(caller_config)
        and not pathlib.Path(config[1]).exists(),
        f"absorb, {label}: glab has a new empty GLAB_CONFIG_DIR, gone after the run: {config}",
    )

    label = "the source's credential gives no password"
    w, out, branch, (args, env) = absorb("c17-gitlab-login", label, "")
    want = glab_args(GITLAB, branch, *pushed_message(w, branch))
    check(
        args == [want] and env == [f"cwd={w.source} host=<unset> token=<unset>"],
        f"absorb, {label}: glab runs once, {want!r}, with its own login: {args} {env}",
    )

    # An ssh:// origin: the credential is not read, though the helper would give a password.
    label = "an ssh:// origin"
    ssh = "ssh://git@gitlab.example.org/me/dotfiles.git"
    w, out, branch, (args, env) = absorb("c17-gitlab-ssh", label, HELPER_KEY, origin=ssh)
    want = glab_args(ssh, branch, *pushed_message(w, branch))
    check(
        args == [want] and env == [f"cwd={w.source} host=<unset> token=<unset>"],
        f"absorb, {label}: glab runs once, {want!r}, with its own login: {args} {env}",
    )


def absorb_by_hand():
    print("\n== 17: dotfiles-absorb, the request that does not open")
    # A subject with the shell's quotes and specials: the command by hand that absorb prints parses
    # back, in bash, to the words that open the request with that title.
    label = "glab cannot open the request"
    title = """Absorb O'Brien's "edits" of $HOME & `date`; *"""
    w, out, branch, (args, _) = absorb("c17-gitlab-fail", label, HELPER_KEY, fail=True, ABSORB_SUBJECT=title)
    subject, body = pushed_message(w, branch)
    check(
        args == [glab_args(GITLAB, branch, subject, body)] and subject == title,
        f"absorb, {label}: glab runs once with the hook's subject as the title: {args}",
    )
    printed = re.search(r"open it with: (.*?)\r?$", out, re.MULTILINE)
    words = shell_words(printed.group(1), w.env) if printed else []
    want = [
        *("glab", "mr", "create", "-R", GITLAB, "--target-branch", "main", "--source-branch", branch),
        *("--title", title),
    ]
    check(
        f"the branch {branch} is pushed, but the merge request could not be opened" in out
        and words == want
        and "is open." not in out
        and HELPER_KEY not in out,
        f"absorb, {label}: exit 1, the pushed branch and a command that bash parses to {want!r}: "
        f"{words!r} {out[-400:]!r}",
    )

    # The same for gh, on an origin on github.com: gh gets no password, and its command by hand
    # parses back to the title too.
    label = "gh cannot open the request"
    w, out, branch, (args, env) = absorb(
        "c17-github-fail", label, HELPER_KEY, fail=True, origin=GITHUB, ABSORB_SUBJECT=title
    )
    subject, body = pushed_message(w, branch)
    head = ("gh", "pr", "create", "-R", "github.com/owner/dotfiles", "--base", "main", "--head", branch)
    check(
        args == [[*head[1:], "--title", subject, "--body", body]]
        and subject == title
        and env == [f"cwd={w.source} host=<unset> token=<unset>"],
        f"absorb, {label}: gh runs once with the hook's subject as the title, and no password: {args} {env}",
    )
    printed = re.search(r"open it with: (.*?)\r?$", out, re.MULTILINE)
    words = shell_words(printed.group(1), w.env) if printed else []
    want = [*head, "--title", title]
    check(
        f"the branch {branch} is pushed, but the pull request could not be opened" in out
        and words == want
        and "is open." not in out
        and HELPER_KEY not in out,
        f"absorb, {label}: exit 1, the pushed branch and a command that bash parses to {want!r}: "
        f"{words!r} {out[-400:]!r}",
    )


def absorb_failed_source_check():
    """A failing `chezmoi state` or `chezmoi cat`, or empty `written`/`rendered` strings, inside
    `unchanged_in_source` must never compare equal and silently re-add the live edit."""
    for label, exit_code in (("failing chezmoi state/cat", 1), ("empty state/hash output", 0)):
        w = absorb_world(f"absorb-failed-{exit_code}")
        base = w.head()
        (w.home / ".plain").write_text("plain live\n")
        stub = (w.bindir / "chezmoi").read_text()
        (w.bindir / "chezmoi").write_text(
            stub.replace(
                "exec ",
                f'[ "$1" = state ] && exit {exit_code}\n[ "$1" = cat ] && exit {exit_code}\nexec ',
                1,
            )
        )
        for hasher in ("sha256sum", "shasum"):
            tool = w.bindir / hasher
            tool.write_text(f"#!/bin/sh\nexit {exit_code}\n")
            tool.chmod(0o755)
        code, out = w.run("dotfiles-absorb", answers="y\n")
        check(
            code == 0 and "chezmoi merge ~/.plain" in out and "[y/N]" not in out and remote_absorbs(w) == [],
            f"absorb, {label} treats file as changed in both sides: exit {code}, "
            f"branches {remote_absorbs(w)}",
        )
        source_kept(w, f"absorb, after {label}", base)

    # An empty managed file whose `chezmoi cat` fails must not match sha256("") of empty stdout.
    w = absorb_world("absorb-failed-cat-empty")
    w.commit("empty file", key="listed", files={"empty_dot_empty": ""})
    w.push()
    w.sync()
    must(["chezmoi", "--no-tty", "apply"], w.env, w.home)
    base = w.head()
    (w.home / ".empty").write_text("empty live\n")
    stub = (w.bindir / "chezmoi").read_text()
    (w.bindir / "chezmoi").write_text(stub.replace("exec ", '[ "$1" = cat ] && exit 1\nexec ', 1))
    code, out = w.run("dotfiles-absorb", answers="y\n")
    check(
        code == 0 and "chezmoi merge ~/.empty" in out and "[y/N]" not in out and remote_absorbs(w) == [],
        f"absorb, failing chezmoi cat on empty file treats file as changed in both sides: exit {code}, "
        f"branches {remote_absorbs(w)}",
    )
    source_kept(w, "absorb, after failed cat on empty file", base)

    # `chezmoi state get` exiting non-zero while still emitting matching `contentsSHA256` must fail
    # `unchanged_in_source` (catches dropping `|| return 1` on the `written=` pipeline alone).
    w = absorb_world("absorb-failed-state-with-hash")
    base = w.head()
    (w.home / ".plain").write_text("plain live\n")
    real_chezmoi = shutil.which("chezmoi")
    stub = (w.bindir / "chezmoi").read_text()
    (w.bindir / "chezmoi").write_text(
        stub.replace(
            "exec ",
            f'if [ "$1" = state ]; then "{real_chezmoi}" "$@"; exit 1; fi\nexec ',
            1,
        )
    )
    code, out = w.run("dotfiles-absorb", answers="y\n")
    check(
        code == 0 and "chezmoi merge ~/.plain" in out and "[y/N]" not in out and remote_absorbs(w) == [],
        f"absorb, failing chezmoi state with matching hash treats file as changed in both sides: "
        f"exit {code}, branches {remote_absorbs(w)}",
    )
    source_kept(w, "absorb, after failed state with matching hash", base)


def absorb_edges():
    print("\n== 17: dotfiles-absorb, the stops")
    w = absorb_world("absorb-edges")
    (w.home / ".plain").write_text("plain live\n")

    # main ahead of origin/main, which has not moved.
    first = w.head()
    w.commit("local", cwd=w.source)
    code, out = w.run("dotfiles-absorb", answers="y\n")
    check(
        code == 1 and "is not main at or behind origin/main" in out and "[y/N]" not in out,
        f"absorb, main ahead of origin/main: exit {code}, 1, no question",
    )
    must(["git", "reset", "-q", "--hard", first], w.env, w.source)

    w.commit("later", key="listed")
    w.push()
    before = w.origin_main()
    code, out = w.run("dotfiles-absorb", answers="y\n", terminal=False)
    check(
        code == 1 and "not a terminal" in out and w.origin_main() == before and remote_absorbs(w) == [],
        f"absorb without a terminal: exit {code}, 1, before the fetch, nothing pushed",
    )
    code, out = w.run("dotfiles-absorb", "x")
    check(code == 2 and "usage:" in out, f"absorb with an argument: exit {code}, 2")

    base = w.head()

    def git(*args):
        return lambda: must(["git", *args], w.env, w.source)

    def restore():
        must(["git", "reset", "-q", "--hard", base], w.env, w.source)
        must(["git", "clean", "-q", "-f"], w.env, w.source)

    other = "local changes other than modified files"
    for label, setup, undo, text in (
        ("a detached HEAD", git("switch", "-q", "--detach"), git("switch", "-q", "main"), "is not main"),
        (
            "a main diverged from origin/main",
            lambda: w.commit("local", cwd=w.source),
            restore,
            "is not main at or behind origin/main",
        ),
        ("an untracked file", lambda: (w.source / "stray").write_text("stray\n"), restore, other),
        ("a deleted file", (w.source / "dot_zshrc").unlink, restore, other),
        ("a staged deletion", git("rm", "-q", "dot_zshrc"), restore, other),
        (
            "an added file",
            lambda: ((w.source / "dot_added").write_text("added\n"), git("add", "dot_added")()),
            restore,
            other,
        ),
        ("a renamed file", git("mv", "dot_zshrc", "dot_zshrc_renamed"), restore, other),
    ):
        setup()
        code, out = w.run("dotfiles-absorb", answers="y\n")
        check(
            code == 1 and text in out and remote_absorbs(w) == [] and "[y/N]" not in out,
            f"absorb, {label}: exit {code}, 1, {text!r}, no question, nothing pushed",
        )
        undo()
    source_kept(w, "absorb, after the stops", base)

    # A review quit early, in the hunks of the files to re-add, and a chezmoi diff that fails:
    # each stops before the question.
    (w.home / ".plain").write_text("".join(f"live line {n}\n" for n in range(20_000)))
    use_pager(w, "quit-pager", QUIT_PAGER)
    code, out = w.run("dotfiles-absorb", answers="y\n")
    check(
        code == 1 and "you quit the review early; nothing is absorbed" in out and "[y/N]" not in out,
        f"absorb, a review quit early: exit {code}, 1, the line, no question",
    )
    del w.env["GIT_PAGER"]
    stub = (w.bindir / "chezmoi").read_text()
    (w.bindir / "chezmoi").write_text(stub.replace("exec ", '[ "$1" = diff ] && exit 3\nexec ', 1))
    code, out = w.run("dotfiles-absorb", answers="y\n")
    check(code == 3 and "[y/N]" not in out, f"absorb, a chezmoi diff that fails: exit {code}, 3, no question")
    (w.bindir / "chezmoi").write_text(stub)
    (w.home / ".plain").write_text("plain live\n")
    source_kept(w, "absorb, after the reviews", base)

    # HEAD is behind origin/main (the commit "later" is fetched, not merged): allowed. The remote
    # refuses the push.
    hook = w.remote / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    code, out = w.run("dotfiles-absorb", answers="y\n")
    local = local_absorbs(w)
    check(
        code == 1 and "was refused" in out and remote_absorbs(w) == [] and len(local) == 1,
        f"absorb, a refused push: exit {code}, 1, the branch stays local {local}",
    )
    if len(local) == 1:
        parent = must(["git", "rev-parse", f"{local[0]}^"], w.env, w.source)
        check(
            local[0].removeprefix("refs/heads/") in out and parent == base,
            f"absorb, a refused push: the output names the branch, on HEAD {base[:7]} ({parent[:7]})",
        )
    branch = must(["git", "symbolic-ref", "--short", "HEAD"], w.env, w.source)
    changes = must(["git", "status", "--porcelain"], w.env, w.source)
    check(
        branch == "main" and w.head() == base and changes == "", "absorb, a refused push: HEAD is main, clean"
    )


# ---------------------------------------------------------------- static checks ----


def receivers(name):
    """The hosts that receive ~/.local/bin/<name>."""
    if name == "dotfiles-merge":
        return [TEMPLATE_HOST]
    return list(DATA["machines"])


def clause_9():
    print("\n== 9: bash -n and shellcheck")
    env = dict(os.environ)
    for name, template in (
        ("dotfiles-update", UPDATE),
        ("dotfiles-merge", MERGE),
        ("dotfiles-absorb", ABSORB),
    ):
        for host in receivers(name):
            path = scratch("lint") / name
            path.write_text(render(template, host))
            syntax = subprocess.run(
                ["bash", "-n", str(path)],  # noqa: S607 -- bash runs from PATH
                capture_output=True,
                text=True,
                check=False,
                timeout=60,
            )
            check(syntax.returncode == 0, f"bash -n {name} ({host}) {syntax.stderr.strip()}")
            lint = subprocess.run(
                ["shellcheck", "-S", "warning", str(path)],  # noqa: S607 -- shellcheck runs from PATH
                capture_output=True,
                text=True,
                env=env,
                check=False,
                timeout=60,
            )
            check(lint.returncode == 0, f"shellcheck {name} ({host}) {lint.stdout.strip()}")


def clause_12():
    print("\n== 12: one code path")
    calls = {"diff": [], "apply": []}
    absorb_applies = []
    for path in SOURCE.rglob("*"):
        rel = path.relative_to(SOURCE)
        if not path.is_file() or rel.parts[0] in (".git", ".claude", "tests") or rel.name == "README.md":
            continue
        for number, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
            if path == ABSORB:
                # dotfiles-absorb shows the hunks of single files with chezmoi diff, and applies
                # nothing: no line that is not a comment names chezmoi apply.
                if not line.lstrip().startswith("#") and re.search(r"\bchezmoi\s+apply\b", line):
                    absorb_applies.append(f"{rel}:{number}")
                continue
            match = re.match(r"\s*(?:if\s+)?(?:!\s*)?chezmoi\s+(diff|apply)\b", line)
            if match:
                calls[match.group(1)].append(f"{rel}:{number}")
    check(absorb_applies == [], f"dotfiles-absorb calls no chezmoi apply: {absorb_applies}")
    for verb, where in calls.items():
        check(
            len(where) == 1 and where[0].startswith(".chezmoitemplates/dotfiles-update-steps.sh"),
            f"chezmoi {verb} is called once, in the shared template: {where}",
        )
    for template in (UPDATE, MERGE):
        check(
            template.read_text().count(SHARED_INCLUDE) == 1,
            f"{template.relative_to(SOURCE)} includes the shared template once",
        )


def main():
    RUN["pty"] = pty_available()
    if RUN["pty"]:
        print("The answers go to a pseudo-terminal.")
    else:
        print(
            "No pseudo-terminal opens here: the runs with answers use a copy of each script "
            f"whose terminal test {TERMINAL_TEST!r} is `false`, and a pipe. Clause 6 runs the "
            "script itself."
        )
    for tool in ("chezmoi", "git", "bash", "ssh-keygen", "shellcheck"):
        if shutil.which(tool) is None:
            print(f"update-check: {tool} is not on the PATH")
            return 1
    with tempfile.TemporaryDirectory(prefix="update-check-") as tmp:
        RUN["root"] = pathlib.Path(tmp)
        KEYS["listed"] = make_key("listed")
        KEYS["other"] = make_key("other")
        try:
            SCRIPTS["dotfiles-update"] = render(UPDATE, TEMPLATE_HOST)
            SCRIPTS["dotfiles-merge"] = render(MERGE, TEMPLATE_HOST, signing_data(str(KEYS["listed"])))
            SCRIPTS["dotfiles-absorb"] = render(ABSORB, TEMPLATE_HOST)
        except (OSError, RuntimeError) as error:
            print(f"update-check: the scripts do not render: {error}")
            return 1
        for case in (
            clause_1,
            clause_2,
            clause_2_backends,
            clause_3,
            clause_4,
            clause_5,
            clause_6,
            clause_7,
            update_edges,
            clause_9,
            clause_11,
            merge_edges,
            clause_12,
            clause_13,
            merge_touchid,
            clause_14,
            clause_15,
            clause_16,
            clause_17,
            absorb_answers,
            absorb_requests,
            absorb_by_hand,
            absorb_edges,
            absorb_failed_source_check,
        ):
            try:
                case()
            except (RuntimeError, subprocess.TimeoutExpired) as error:
                fail(f"{case.__name__}: {error}")
    if failures:
        print(f"\nupdate-check: {len(failures)} failure(s)")
        return 1
    print("\nupdate-check: all checks pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
