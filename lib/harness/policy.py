"""Canonical security policy for secret read-denies, immutable control-path write-denies,
Antigravity URL grant compilation, and cross-frontend / OS-sandbox invariant checks.

This module is the typed source of truth for the cross-frontend security invariants enforced by
`tests/harness/policy.py` and consumed by `lib/harness/sandbox.py` and
`adapters/antigravity/adapter.py`. It has no subcommand; its cases live in
`tests/harness/policy.py`.
"""

import pathlib
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import cast

from . import frontends, network


@dataclass(frozen=True, slots=True)
class SecretPath:
    """One secret path read-denied across frontends, and which frontends may read it."""

    path: str
    directory: bool = False
    owners: tuple[str, ...] = ()
    linux_owners: tuple[str, ...] | None = None
    in_credentials_files: bool = True

    def effective_owners(self, platform: str) -> tuple[str, ...]:
        """The frontends permitted to read this path in `srt` on `platform`."""
        if platform == "linux" and self.linux_owners is not None:
            return self.linux_owners
        return self.owners

    def guard_pattern(self, home: str = "{home}") -> str:
        """The path-guard glob pattern for this secret under `home`."""
        base = _replace_tilde(self.path, home)
        return f"{base}/**" if self.directory else base

    def read_rule(self, home: str = "/{home}") -> str:
        """The Claude Code `Read(...)` deny rule for this secret."""
        return f"Read({self.guard_pattern(home)})"


@dataclass(frozen=True, slots=True)
class ControlPath:
    """One immutable control or hook path that must be write-denied."""

    path: str
    scope: str
    directory: bool = False
    kaimon_job: bool = False
    read_only_own: bool = False
    in_policy_deny_write: bool = True
    in_template_deny_write: bool = False
    in_template_edit_deny: bool = False
    antigravity_edit_only: bool = False

    def guard_pattern(self, home: str = "{home}") -> str:
        """The path-guard pattern for this control path under `home`."""
        base = _replace_tilde(self.path, home)
        return f"{base}/**" if self.directory else base


@dataclass(frozen=True, slots=True)
class PolicyViolation:
    """One cross-frontend or OS-sandbox policy invariant failure."""

    frontend: str
    surface: str
    path: str
    reason: str


@dataclass(frozen=True, slots=True)
class SecretAuditInput:
    """Rendered policy surfaces checked by `verify_secret_read_denies`."""

    template: Mapping[str, object]
    guard_paths_deny: Sequence[str]
    opencode_read: Mapping[str, str]
    frontend_guards: Mapping[str, Sequence[str]]
    antigravity_read_denies: Sequence[str]
    srt_by_platform: Mapping[str, Mapping[str, Mapping[str, object]]]
    home: pathlib.Path


@dataclass(frozen=True, slots=True)
class ControlAuditInput:
    """Rendered policy surfaces checked by `verify_control_write_denies`."""

    template: Mapping[str, object]
    policy_toml: Mapping[str, Sequence[str]]
    policy_own: Mapping[str, Sequence[str]]
    daemon_kaimon_deny_write: Sequence[str]
    kaimon_sbpl: str
    kaimon_bwrap: Sequence[str]
    srt_by_platform: Mapping[str, Mapping[str, Mapping[str, object]]]
    antigravity_guard: Mapping[str, Sequence[str]]
    antigravity_perm_deny: Sequence[str]
    omp_protected: Collection[str]
    home: pathlib.Path


# The six secret paths that must be read-denied across every non-owning frontend and OS sandbox.
DRIFTED_SECRETS: tuple[str, ...] = (
    "~/.config/anthropic/credentials",
    "~/.gemini/jetski-standalone-oauth-token",
    "~/.config/claudex/.claude.json",
    "~/.gemini/config/mcp_config.json",
    "~/.cache/gh",
    "~/.cache/kaimon/sessions.json",
)

# Canonical table of every secret path guarded across frontends and OS sandboxes.
SECRET_READ_DENIES: tuple[SecretPath, ...] = (
    SecretPath("~/.ssh", directory=True),
    SecretPath("~/.aws", directory=True),
    SecretPath("~/.gnupg", directory=True, in_credentials_files=False),
    SecretPath("~/.netrc"),
    SecretPath("~/.claude.json", owners=("claude",)),
    SecretPath("~/.config/claudex/.claude.json"),
    SecretPath("~/.claude/backups", directory=True, in_credentials_files=False),
    SecretPath("~/.claude/.credentials.json", owners=("claude",)),
    SecretPath("~/.config/anthropic/credentials", directory=True, owners=("claude",)),
    SecretPath("~/.config/kaimon/config.json"),
    SecretPath("~/.config/kaimon/auth-token", owners=("opencode", "omp")),
    SecretPath("~/.config/api-keys", directory=True),
    SecretPath("~/.config/chezmoi", directory=True),
    SecretPath("~/.config/gh/hosts.yml"),
    SecretPath("~/.config/glab-cli/config.yml"),
    SecretPath("~/Library/Application Support/glab-cli/config.yml"),
    SecretPath(
        "~/.config/research-harness/forge",
        directory=True,
        owners=frontends.FRONTENDS,
        linux_owners=(),
    ),
    SecretPath("~/.config/dotfiles-credentials", directory=True),
    SecretPath("~/.config/research-harness/sealed", directory=True),
    SecretPath("~/.omp/agent/.env", owners=("omp",)),
    SecretPath("~/.omp/agent/agent.db", owners=("omp",)),
    SecretPath("~/.omp/agent/agent.db-wal", owners=("omp",)),
    SecretPath("~/.local/share/opencode/auth.json", owners=("opencode",)),
    SecretPath("~/.local/share/opencode/mcp-auth.json", owners=("opencode",)),
    SecretPath("~/.gemini/jetski-standalone-oauth-token", owners=("antigravity",)),
    SecretPath("~/.gemini/config/mcp_config.json", owners=("antigravity",)),
    SecretPath("~/.cache/gh", directory=True, in_credentials_files=False),
    SecretPath("~/.cache/kaimon/sessions.json", in_credentials_files=False),
)

# Relative control paths below ~/.gemini/ write-denied in Antigravity's OS sandbox.
ANTIGRAVITY_CONTROL_REL: tuple[str, ...] = (
    "config/hooks.json",
    "config/hooks",
    "config/guard-paths.json",
    "config/mcp_config.json",
    "config/config.json",
    "config/harness-grants.json",
    "antigravity-cli/settings.json",
)

# Relative control paths below oh-my-pi's agent directory write-denied in srt and the omp guard.
OMP_CONTROL_NAMES: tuple[str, ...] = (
    "hooks",
    "extensions",
    "config.yml",
    "harness.yml",
    ".env",
    "guard-paths.json",
    "models.yml",
    "mcp.json",
)

# Canonical table of immutable control and hook paths across all frontends and Kaimon.
CONTROL_WRITE_DENIES: tuple[ControlPath, ...] = (
    ControlPath("~/.gemini/config/hooks.json", "antigravity"),
    ControlPath("~/.gemini/config/hooks", "antigravity", directory=True),
    ControlPath("~/.gemini/config/guard-paths.json", "antigravity"),
    ControlPath("~/.gemini/config/mcp_config.json", "antigravity", read_only_own=True),
    ControlPath("~/.gemini/config/config.json", "antigravity", antigravity_edit_only=True),
    ControlPath("~/.gemini/config/harness-grants.json", "antigravity", antigravity_edit_only=True),
    ControlPath("~/.gemini/antigravity-cli/settings.json", "antigravity"),
    ControlPath(
        "~/.claude/hooks",
        "claude",
        directory=True,
        in_policy_deny_write=False,
        in_template_deny_write=True,
        in_template_edit_deny=True,
    ),
    ControlPath(
        "~/.claude/settings.json",
        "claude",
        in_policy_deny_write=False,
        in_template_deny_write=True,
        in_template_edit_deny=True,
    ),
    ControlPath(
        "~/.claude/settings.local.json",
        "claude",
        in_policy_deny_write=False,
        in_template_deny_write=True,
        in_template_edit_deny=True,
    ),
    ControlPath(
        "~/.claude/statusline-command.sh",
        "claude",
        in_policy_deny_write=True,
        in_template_deny_write=True,
        in_template_edit_deny=True,
    ),
    ControlPath(
        "~/.config/claudex/statusline-command.sh",
        "claude",
        in_policy_deny_write=True,
        in_template_deny_write=True,
        in_template_edit_deny=False,
    ),
    ControlPath("~/.omp/agent/hooks", "omp", directory=True, in_policy_deny_write=False),
    ControlPath("~/.omp/agent/extensions", "omp", directory=True, in_policy_deny_write=True),
    ControlPath("~/.omp/agent/config.yml", "omp", in_policy_deny_write=True),
    ControlPath("~/.omp/agent/harness.yml", "omp", in_policy_deny_write=False),
    ControlPath("~/.omp/agent/models.yml", "omp", in_policy_deny_write=True),
    ControlPath("~/.omp/agent/mcp.json", "omp", in_policy_deny_write=True),
    ControlPath("~/.omp/agent/.env", "omp", in_policy_deny_write=False),
    ControlPath("~/.omp/agent/guard-paths.json", "omp", in_policy_deny_write=False),
    ControlPath("~/.config/opencode", "opencode", directory=True, in_policy_deny_write=False),
    ControlPath(
        "~/Research/.kaimon/tools.json",
        "shared",
        kaimon_job=True,
        in_policy_deny_write=False,
        in_template_deny_write=True,
        in_template_edit_deny=True,
    ),
)


def _replace_tilde(path: str, home: str) -> str:
    if path == "~":
        return home
    if path.startswith("~/"):
        return home + path[1:]
    return path


def expand_home(path: str, home: pathlib.Path) -> str:
    """Replace a leading `~` or `~/` in `path` with `home`."""
    return _replace_tilde(path, str(home))


def _str_list(value: object) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [item for item in cast("Sequence[object]", value) if isinstance(item, str)]


def antigravity_url_rules(host: str, *, execute: bool) -> tuple[str, ...]:
    """Antigravity URL grant rules for one host: `read_url`, `execute_url` (when `execute` is
    True), and `download_url`."""
    if execute:
        return (f"read_url({host})", f"execute_url({host})", f"download_url({host})")
    return (f"read_url({host})", f"download_url({host})")


def antigravity_network_grants(lists: Mapping[str, object]) -> list[str]:
    """Compile merged network `lists` into Antigravity URL allow grants after portless `deny`
    filtering. Kept `allow` hosts get `read_url`, `execute_url` and `download_url`; kept `fetch`
    hosts get only `read_url` and `download_url`."""
    whole_deny = [d for d in _str_list(lists.get("deny", ())) if ":" not in d]

    def kept(hosts: Sequence[str]) -> list[str]:
        return [h for h in hosts if not any(network.denies(d, h) for d in whole_deny)]

    out: list[str] = []
    for host in kept(_str_list(lists.get("allow", ()))):
        out.extend(antigravity_url_rules(host, execute=True))
    for host in kept(_str_list(lists.get("fetch", ()))):
        out.extend(antigravity_url_rules(host, execute=False))
    return list(dict.fromkeys(out))


def _template_lists(template: Mapping[str, object]) -> tuple[set[str], set[str], set[str], set[str]]:
    """Extract `(permissions.deny, denyRead, denyWrite, credentials.files paths)` from `template`."""
    perms = cast("Mapping[str, object]", template.get("permissions", {}))
    sbox = cast("Mapping[str, object]", template.get("sandbox", {}))
    fs = cast("Mapping[str, object]", sbox.get("filesystem", {}))
    creds = cast("Mapping[str, object]", sbox.get("credentials", {}))
    cred_entries = cast("Sequence[object]", creds.get("files", ()))
    cred_paths = {
        p
        for item in cred_entries
        if isinstance(item, Mapping)
        and isinstance((p := cast("Mapping[str, object]", item).get("path")), str)
    }
    return (
        set(_str_list(perms.get("deny", ()))),
        set(_str_list(fs.get("denyRead", ()))),
        set(_str_list(fs.get("denyWrite", ()))),
        cred_paths,
    )


def _extract_deny_write_paths(entries: object) -> list[str]:
    """Extract all path strings from an `srt` `filesystem.denyWrite` list (both plain strings and
    `{"path": ..., "literal": True}` objects)."""
    if not isinstance(entries, Sequence):
        return []
    out: list[str] = []
    for item in cast("Sequence[object]", entries):
        if isinstance(item, str):
            out.append(item)
        elif isinstance(item, Mapping):
            path = cast("Mapping[str, object]", item).get("path")
            if isinstance(path, str):
                out.append(path)
    return out


def _is_covered(target: str, roots: Sequence[str]) -> bool:
    """Whether `target` equals or lies below any literal path in `roots`."""
    target_path = pathlib.PurePosixPath(target)
    return any(
        not any(c in root for c in "*?[]") and target_path.is_relative_to(pathlib.PurePosixPath(root))
        for root in roots
    )


def _has_bwrap_ro_bind(args: Sequence[str], target: str) -> bool:
    """Whether `args` contains the consecutive triple `("--ro-bind", target, target)`."""
    return any(
        args[i] == "--ro-bind" and args[i + 1] == target and args[i + 2] == target
        for i in range(len(args) - 2)
    )


def _check_secret_srt(
    secret: SecretPath,
    expanded: str,
    srt_by_platform: Mapping[str, Mapping[str, Mapping[str, object]]],
) -> list[PolicyViolation]:
    """Verify `secret` across every platform and frontend in `srt_by_platform`."""
    violations: list[PolicyViolation] = []
    for plat, per_fe in srt_by_platform.items():
        owners = secret.effective_owners(plat)
        for fe in frontends.FRONTENDS:
            fs = cast("Mapping[str, object]", per_fe[fe]["filesystem"])
            allow_read = set(_str_list(fs.get("allowRead", ())))
            deny_read = set(_str_list(fs.get("denyRead", ())))
            surface = f"srt:{plat}"
            if fe in owners:
                if expanded not in allow_read:
                    violations.append(
                        PolicyViolation(fe, surface, secret.path, f"missing from {fe} allowRead")
                    )
                if expanded in deny_read:
                    violations.append(
                        PolicyViolation(fe, surface, secret.path, f"present in {fe} denyRead despite own")
                    )
            else:
                if expanded not in deny_read and f"{expanded}/*" not in deny_read:
                    violations.append(
                        PolicyViolation(fe, surface, secret.path, f"missing from {fe} denyRead")
                    )
                if expanded in allow_read:
                    violations.append(
                        PolicyViolation(fe, surface, secret.path, f"unexpectedly present in {fe} allowRead")
                    )
    return violations


def verify_secret_read_denies(
    audit: SecretAuditInput,
    secrets: Sequence[SecretPath] = SECRET_READ_DENIES,
) -> list[PolicyViolation]:
    """Verify every secret path in `secrets` across the template, guard lists, permissions, and
    macOS/Linux OS sandboxes for all four frontends."""
    violations: list[PolicyViolation] = []
    perm_deny, tpl_deny_read, _, tpl_creds = _template_lists(audit.template)
    gp_deny = set(audit.guard_paths_deny)
    agy_read_denies = set(audit.antigravity_read_denies)
    home_str = str(audit.home)

    for secret in secrets:
        expanded = expand_home(secret.path, audit.home)
        if secret.read_rule("/{home}") not in perm_deny:
            violations.append(
                PolicyViolation(
                    "claude",
                    "settings.proposal.json:permissions.deny",
                    secret.path,
                    f"missing {secret.read_rule('/{home}')}",
                )
            )
        if secret.path not in tpl_deny_read:
            violations.append(
                PolicyViolation(
                    "claude",
                    "settings.proposal.json:sandbox.filesystem.denyRead",
                    secret.path,
                    "missing from sandbox.filesystem.denyRead",
                )
            )
        if secret.in_credentials_files and secret.path not in tpl_creds:
            violations.append(
                PolicyViolation(
                    "claude",
                    "settings.proposal.json:sandbox.credentials.files",
                    secret.path,
                    "missing from sandbox.credentials.files",
                )
            )
        pattern_tpl = secret.guard_pattern("{home}")
        if pattern_tpl not in gp_deny:
            violations.append(
                PolicyViolation("shared", "guard-paths.json", secret.path, f"missing {pattern_tpl}")
            )
        if audit.opencode_read.get(pattern_tpl) != "deny":
            violations.append(
                PolicyViolation("opencode", "opencode.jsonc", secret.path, f"read rule {pattern_tpl} != deny")
            )
        pattern_home = secret.guard_pattern(home_str)
        for fe, guard_list in audit.frontend_guards.items():
            if pattern_home not in guard_list:
                violations.append(
                    PolicyViolation(fe, f"{fe}-guard", secret.path, f"missing {pattern_home} from guard deny")
                )
        if f"read_file({expanded})" not in agy_read_denies:
            violations.append(
                PolicyViolation(
                    "antigravity",
                    "antigravity-permissions",
                    secret.path,
                    f"missing read_file({expanded})",
                )
            )
        violations.extend(_check_secret_srt(secret, expanded, audit.srt_by_platform))
    return violations


def _check_control_srt(
    control: ControlPath,
    expanded: str,
    srt_by_platform: Mapping[str, Mapping[str, Mapping[str, object]]],
) -> list[PolicyViolation]:
    """Verify `control` write-denies across every platform and frontend in `srt_by_platform`."""
    violations: list[PolicyViolation] = []
    for plat, per_fe in srt_by_platform.items():
        surface = f"srt:{plat}"
        for fe in frontends.FRONTENDS:
            fs = cast("Mapping[str, object]", per_fe[fe]["filesystem"])
            allow_write = _str_list(fs.get("allowWrite", ()))
            dw_paths = _extract_deny_write_paths(fs.get("denyWrite", ()))
            allow_read = set(_str_list(fs.get("allowRead", ())))
            deny_read = set(_str_list(fs.get("denyRead", ())))
            write_denied = _is_covered(expanded, dw_paths)
            write_allowed = _is_covered(expanded, allow_write)
            if control.scope in (fe, "shared"):
                if not write_denied:
                    violations.append(
                        PolicyViolation(fe, surface, control.path, f"missing write-deny in {fe} srt")
                    )
                if control.read_only_own:
                    if expanded not in allow_read or expanded in deny_read:
                        violations.append(
                            PolicyViolation(
                                fe,
                                surface,
                                control.path,
                                f"read_only_own path must be readable by {fe} srt",
                            )
                        )
                    if expanded not in dw_paths:
                        violations.append(
                            PolicyViolation(
                                fe,
                                surface,
                                control.path,
                                f"read_only_own path must be in {fe} denyWrite",
                            )
                        )
            elif write_allowed and not write_denied:
                violations.append(
                    PolicyViolation(
                        fe,
                        surface,
                        control.path,
                        f"writable by non-owning frontend {fe} without denyWrite",
                    )
                )
    return violations


def _check_control_guards(
    control: ControlPath,
    expanded: str,
    audit: ControlAuditInput,
) -> list[PolicyViolation]:
    """Verify frontend-specific guard and permission rules for `control`."""
    violations: list[PolicyViolation] = []
    if control.scope == "antigravity":
        ag_deny = set(audit.antigravity_guard.get("deny", ()))
        ag_edit = set(audit.antigravity_guard.get("edit", ()))
        if control.antigravity_edit_only:
            if expanded not in ag_edit:
                violations.append(
                    PolicyViolation(
                        "antigravity",
                        "antigravity-guard",
                        control.path,
                        "missing from antigravity guard edit list",
                    )
                )
            if expanded in ag_deny:
                violations.append(
                    PolicyViolation(
                        "antigravity",
                        "antigravity-guard",
                        control.path,
                        "edit-only path must not appear in antigravity guard deny list",
                    )
                )
        else:
            pat = control.guard_pattern(str(audit.home))
            if pat not in ag_deny:
                violations.append(
                    PolicyViolation(
                        "antigravity",
                        "antigravity-guard",
                        control.path,
                        f"missing {pat} from antigravity guard deny list",
                    )
                )
        if f"write_file({expanded})" not in audit.antigravity_perm_deny:
            violations.append(
                PolicyViolation(
                    "antigravity",
                    "antigravity-permissions",
                    control.path,
                    f"missing write_file({expanded}) in render_permissions deny",
                )
            )
    if control.scope == "omp" and expanded.lower() not in audit.omp_protected:
        violations.append(
            PolicyViolation(
                "omp",
                "omp-guard",
                control.path,
                "missing from hooks/guard/frontends/omp.py protected_paths()",
            )
        )
    return violations


def verify_control_write_denies(
    audit: ControlAuditInput,
    controls: Sequence[ControlPath] = CONTROL_WRITE_DENIES,
) -> list[PolicyViolation]:
    """Verify every immutable control path in `controls` across `sandbox/policy.toml`,
    `sandbox/daemon.toml`, `settings/settings.proposal.json`, frontend guards/permissions, and
    macOS/Linux OS sandboxes."""
    violations: list[PolicyViolation] = []
    perm_deny, _, tpl_deny_write, _ = _template_lists(audit.template)

    for control in controls:
        expanded = expand_home(control.path, audit.home)
        if control.in_policy_deny_write and control.path not in audit.policy_toml.get(control.scope, ()):
            violations.append(
                PolicyViolation(
                    control.scope,
                    "sandbox/policy.toml",
                    control.path,
                    f"missing from [frontend.{control.scope}] deny_write",
                )
            )
        if control.read_only_own and control.path not in audit.policy_own.get(control.scope, ()):
            violations.append(
                PolicyViolation(
                    control.scope,
                    "sandbox/policy.toml",
                    control.path,
                    f"missing from [frontend.{control.scope}] own",
                )
            )
        if control.in_template_deny_write and control.path not in tpl_deny_write:
            violations.append(
                PolicyViolation(
                    "claude",
                    "settings.proposal.json:sandbox.filesystem.denyWrite",
                    control.path,
                    "missing from sandbox.filesystem.denyWrite",
                )
            )
        if control.in_template_edit_deny:
            edit_rule = f"Edit({control.guard_pattern('/{home}')})"
            if edit_rule not in perm_deny:
                violations.append(
                    PolicyViolation(
                        "claude",
                        "settings.proposal.json:permissions.deny",
                        control.path,
                        f"missing {edit_rule}",
                    )
                )
        if control.kaimon_job:
            if control.path not in audit.daemon_kaimon_deny_write:
                violations.append(
                    PolicyViolation(
                        "kaimon",
                        "sandbox/daemon.toml",
                        control.path,
                        "missing from [job.kaimon] deny_write",
                    )
                )
            if f'(subpath "{expanded}")' not in audit.kaimon_sbpl:
                violations.append(
                    PolicyViolation(
                        "kaimon",
                        "jobsandbox:darwin",
                        control.path,
                        f'missing (subpath "{expanded}") in kaimon SBPL',
                    )
                )
            if not _has_bwrap_ro_bind(audit.kaimon_bwrap, expanded):
                violations.append(
                    PolicyViolation(
                        "kaimon",
                        "jobsandbox:linux",
                        control.path,
                        f"missing --ro-bind {expanded} in kaimon bwrap_args",
                    )
                )
        violations.extend(_check_control_guards(control, expanded, audit))
        violations.extend(_check_control_srt(control, expanded, audit.srt_by_platform))
    return violations
