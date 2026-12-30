"""The cases of `harness.policy`: canonical secret read-denies, immutable control-path
write-denies, Antigravity URL grant compilation, cross-frontend/OS-sandbox invariants (macOS and
Linux `srt` plus `jobsandbox`), and synthetic drift detection."""

import copy
import importlib
import pathlib
import sys
import tempfile
from collections.abc import Callable
from typing import Any, cast
from unittest import mock

from harness import REPO, frontends, jobsandbox, jsonio, network, policy, profile, sandbox
from harness.jsonio import JsonValue

ABSORBED_HOSTS = (
    "aaai.org",
    "acm.org",
    "aimspress.com",
    "aip.org",
    "anl.gov",
    "caltech.edu",
    "centre-mersenne.org",
    "colloquiam.com",
    "emilyriehl.github.io",
    "esaim-m2an.org",
    "frontiersin.org",
    "ieee.org",
    "ijcai.org",
    "jhu.edu",
    "jmlr.org",
    "mathnet.ru",
    "mdpi-res.com",
    "mlr.press",
    "nd.edu",
    "plos.org",
    "sciencedirectassets.com",
    "scipedia.com",
    "siam.org",
    "springer.com",
)
RETAINED_SUBDOMAINS = (
    "dl.acm.org",
    "pubs.aip.org",
    "ieeexplore.ieee.org",
    "epubs.siam.org",
    "link.springer.com",
)

type CheckFn = Callable[[object, str], None]
_read_network = cast("Callable[..., dict[str, object]]", vars(network)["read"])


def _as_dict(value: object) -> dict[str, JsonValue]:
    if not isinstance(value, dict):
        raise TypeError(f"expected dict, got {type(value).__name__}")
    return cast("dict[str, JsonValue]", value)


def _as_str_list(value: object) -> list[str]:
    if not isinstance(value, list):
        raise TypeError(f"expected list, got {type(value).__name__}")
    items = cast("list[object]", value)
    if not all(isinstance(x, str) for x in items):
        raise TypeError("expected list of str")
    return cast("list[str]", items)


def _load_omp_protected(home: pathlib.Path) -> frozenset[str]:
    """Import `guard.frontends.omp` in isolation and return its `protected_paths()` for `home`."""
    hooks_dir = str(REPO / "hooks")
    sys.path.insert(0, hooks_dir)
    try:
        omp_guard = importlib.import_module("guard.frontends.omp")
        agent = home / ".omp" / "agent"
        with (
            mock.patch.object(omp_guard, "INSTALLED", agent),
            mock.patch.object(omp_guard, "agent_dir", return_value=str(agent)),
        ):
            omp_guard.protected_paths.cache_clear()
            try:
                return frozenset(cast("frozenset[str]", omp_guard.protected_paths()))
            finally:
                omp_guard.protected_paths.cache_clear()
    finally:
        sys.path.remove(hooks_dir)


def _build_audit_inputs(
    home: pathlib.Path,
) -> tuple[policy.SecretAuditInput, policy.ControlAuditInput]:
    """Render all four frontends, OS sandboxes (darwin + linux) and Kaimon job sandbox for `home`."""
    with tempfile.TemporaryDirectory(prefix="policy-audit-") as tmp:
        prof = profile.load(profile.DUMMY, home=str(home))
        absent = pathlib.Path(tmp) / "no-overlay.toml"
        template = cast("dict[str, object]", jsonio.load(REPO / "settings" / "settings.proposal.json"))
        gp = cast("dict[str, object]", jsonio.load(REPO / "settings" / "guard-paths.json"))
        gp_deny = _as_str_list(gp["deny"])

        claude_ad: Any = frontends.adapter("claude")
        opencode_ad: Any = frontends.adapter("opencode")
        omp_ad: Any = frontends.adapter("omp")
        agy_ad: Any = frontends.adapter("antigravity")

        emitted, _, _ = opencode_ad.collect_rules()
        opencode_read: dict[str, str] = dict(emitted["read"])

        rendered_cfg = cast("dict[str, Any]", claude_ad.settings_template(prof, absent))
        sandbox_obj = cast("dict[str, object]", rendered_cfg["sandbox"])
        sbox_policy = sandbox.load_policy(sandbox.POLICY)

        omp_guard_obj = _as_dict(jsonio.loads(cast("str", omp_ad.guard_paths(prof)), where="omp guard"))
        agy_root = home / ".gemini"
        agy_guard_obj = _as_dict(
            jsonio.loads(cast("str", agy_ad.guard_paths(prof, agy_root)), where="agy guard")
        )
        agy_rules, _ = agy_ad.render_permissions(rendered_cfg, prof, agy_root)

        srt_by_platform: dict[str, dict[str, dict[str, object]]] = {}
        for plat in ("darwin", "linux"):
            per_fe: dict[str, dict[str, object]] = {}
            for fe in frontends.FRONTENDS:
                opencode_dir = home / ".config" / "opencode" if fe == "opencode" else None
                machine = sandbox.Machine(home, "/tmp", plat, (), opencode_dir=opencode_dir)  # noqa: S108 -- synthetic Machine.tmpdir
                per_fe[fe] = sandbox.installed_settings(fe, sandbox_obj, sbox_policy, machine, ())
            srt_by_platform[plat] = per_fe

        daemon = jobsandbox.load(jobsandbox.POLICY)
        kaimon_sbpl = jobsandbox.profile(
            daemon,
            "kaimon",
            home,
            jobsandbox.UserDirs("/private/var/folders/t", "/private/var/folders/c"),
            home / "Research" / "Harness",
        )
        kaimon_bwrap = jobsandbox.bwrap_args(
            daemon,
            "kaimon",
            home,
            jobsandbox.LinuxRoot((), ()),
            home / "Research" / "Harness",
        )

        opencode_rendered_deny = _as_str_list(
            _as_dict(
                jsonio.loads(profile.render_file(REPO / "settings" / "guard-paths.json", prof), where="gp")
            )["deny"]
        )
        secret_input = policy.SecretAuditInput(
            template=template,
            guard_paths_deny=gp_deny,
            opencode_read=opencode_read,
            frontend_guards={
                "opencode": opencode_rendered_deny,
                "omp": _as_str_list(omp_guard_obj["deny"]),
                "antigravity": _as_str_list(agy_guard_obj["deny"]),
            },
            antigravity_read_denies=list(cast("list[str]", agy_rules["deny"])),
            srt_by_platform=srt_by_platform,
            home=home,
        )
        control_input = policy.ControlAuditInput(
            template=template,
            policy_toml={fe: sbox_policy.frontends[fe].deny_write for fe in frontends.FRONTENDS},
            policy_own={fe: sbox_policy.frontends[fe].own for fe in frontends.FRONTENDS},
            daemon_kaimon_deny_write=daemon.kaimon.deny_write,
            kaimon_sbpl=kaimon_sbpl,
            kaimon_bwrap=kaimon_bwrap,
            srt_by_platform=srt_by_platform,
            antigravity_guard={
                "deny": _as_str_list(agy_guard_obj["deny"]),
                "edit": _as_str_list(agy_guard_obj["edit"]),
            },
            antigravity_perm_deny=list(cast("list[str]", agy_rules["deny"])),
            omp_protected=_load_omp_protected(home),
            home=home,
        )
        return secret_input, control_input


def _network_grant_cases(check: CheckFn) -> None:
    """`antigravity_url_rules` and `antigravity_network_grants` cases."""
    check(
        policy.antigravity_url_rules("arxiv.org", execute=True)
        == ("read_url(arxiv.org)", "execute_url(arxiv.org)", "download_url(arxiv.org)"),
        "allow host emits read_url, execute_url and download_url",
    )
    check(
        policy.antigravity_url_rules("hal.science", execute=False)
        == ("read_url(hal.science)", "download_url(hal.science)"),
        "fetch host emits read_url and download_url without execute_url",
    )
    compiled = policy.antigravity_network_grants(
        {
            "allow": ["arxiv.org", "blocked.example", "sub.denied.example", "port.example"],
            "fetch": ["hal.science", "drop-fetch.example"],
            "deny": ["blocked.example", "*.denied.example", "drop-fetch.example", "port.example:443"],
        }
    )
    check(
        compiled
        == [
            "read_url(arxiv.org)",
            "execute_url(arxiv.org)",
            "download_url(arxiv.org)",
            "read_url(port.example)",
            "execute_url(port.example)",
            "download_url(port.example)",
            "read_url(hal.science)",
            "download_url(hal.science)",
        ],
        f"antigravity_network_grants filters portless denies, keeps port-scoped denies, and omits "
        f"execute_url for fetch hosts: {compiled}",
    )
    shipped = _read_network(network.LIST, missing_ok=False)
    allow_set = set(_as_str_list(shipped["allow"]))
    check(
        set(ABSORBED_HOSTS) <= allow_set
        and set(RETAINED_SUBDOMAINS) <= allow_set
        and "tum.de" not in allow_set
        and "127.0.0.1:4173" not in allow_set
        and "127.0.0.1:4174" not in allow_set,
        "settings/network.toml absorbs all 24 public hosts, keeps all 5 subdomains, and excludes "
        "tum.de and local preview ports",
    )


def _real_invariant_cases(
    check: CheckFn,
    secret_input: policy.SecretAuditInput,
    control_input: policy.ControlAuditInput,
) -> None:
    """Cross-frontend secret read-deny and control-path write-deny invariants on shipped files."""
    secret_violations = policy.verify_secret_read_denies(secret_input)
    check(
        secret_violations == [],
        f"every canonical secret path is read-denied across all non-owning frontends and OS sandboxes "
        f"(darwin & linux): {secret_violations[:5]}",
    )
    control_violations = policy.verify_control_write_denies(control_input)
    check(
        control_violations == [],
        f"every canonical immutable control path is write-denied across its frontend, other frontends, "
        f"OS sandboxes (darwin & linux), guards and Kaimon daemon: {control_violations[:5]}",
    )
    # Explicit check for the 6 drifted secrets and antigravity mcp_config.json read-only own.
    secret_paths = {s.path for s in policy.SECRET_READ_DENIES}
    check(
        set(policy.DRIFTED_SECRETS) <= secret_paths and len(policy.DRIFTED_SECRETS) == 6,
        f"all 6 drifted secrets are in SECRET_READ_DENIES: {policy.DRIFTED_SECRETS}",
    )
    home = secret_input.home
    mcp = str(home / ".gemini" / "config" / "mcp_config.json")
    for plat in ("darwin", "linux"):
        agy_fs = cast(
            "dict[str, list[object]]", control_input.srt_by_platform[plat]["antigravity"]["filesystem"]
        )
        check(
            mcp in agy_fs["allowRead"]
            and mcp not in agy_fs["denyRead"]
            and mcp in agy_fs["denyWrite"]
            and {"path": mcp, "literal": True} in agy_fs["denyWrite"],
            f"{plat}: antigravity srt allows reading mcp_config.json while denying writes to it",
        )
        for other in ("claude", "opencode", "omp"):
            other_fs = cast(
                "dict[str, list[object]]", control_input.srt_by_platform[plat][other]["filesystem"]
            )
            check(
                mcp in other_fs["denyRead"] and mcp not in other_fs["allowRead"],
                f"{plat}: {other} srt denies reading antigravity mcp_config.json",
            )


def _synthetic_drift_cases(
    check: CheckFn,
    secret_input: policy.SecretAuditInput,
    control_input: policy.ControlAuditInput,
) -> None:
    """Synthetic drift mutations must each be caught by `verify_secret_read_denies` and
    `verify_control_write_denies` (kills MU8)."""
    home = secret_input.home
    mcp = str(home / ".gemini" / "config" / "mcp_config.json")

    # 1. Drop a secret from guard-paths.json -> violation reported.
    mut_gp = [p for p in secret_input.guard_paths_deny if "mcp_config.json" not in p]
    bad_gp = policy.SecretAuditInput(
        template=secret_input.template,
        guard_paths_deny=mut_gp,
        opencode_read=secret_input.opencode_read,
        frontend_guards=secret_input.frontend_guards,
        antigravity_read_denies=secret_input.antigravity_read_denies,
        srt_by_platform=secret_input.srt_by_platform,
        home=home,
    )
    v_gp = policy.verify_secret_read_denies(bad_gp)
    check(
        any("mcp_config.json" in v.path and v.surface == "guard-paths.json" for v in v_gp),
        f"missing secret in guard-paths.json is caught: {v_gp[:3]}",
    )

    # 2. Drop a secret from a non-owning frontend's linux srt denyRead -> violation reported.
    mut_srt = copy.deepcopy(dict(secret_input.srt_by_platform))
    linux_oc_fs = cast("dict[str, list[object]]", mut_srt["linux"]["opencode"]["filesystem"])
    linux_oc_fs["denyRead"] = [p for p in linux_oc_fs["denyRead"] if p != mcp]
    bad_srt = policy.SecretAuditInput(
        template=secret_input.template,
        guard_paths_deny=secret_input.guard_paths_deny,
        opencode_read=secret_input.opencode_read,
        frontend_guards=secret_input.frontend_guards,
        antigravity_read_denies=secret_input.antigravity_read_denies,
        srt_by_platform=mut_srt,
        home=home,
    )
    v_srt = policy.verify_secret_read_denies(bad_srt)
    check(
        any(v.frontend == "opencode" and "linux" in v.surface and "mcp_config.json" in v.path for v in v_srt),
        f"missing secret in linux opencode srt denyRead is caught: {v_srt[:3]}",
    )

    # 3. Drop a secret from settings.proposal.json permissions.deny -> violation reported.
    mut_tpl = copy.deepcopy(dict(secret_input.template))
    perms = cast("dict[str, list[str]]", mut_tpl["permissions"])
    perms["deny"] = [r for r in perms["deny"] if "sessions.json" not in r]
    bad_tpl = policy.SecretAuditInput(
        template=mut_tpl,
        guard_paths_deny=secret_input.guard_paths_deny,
        opencode_read=secret_input.opencode_read,
        frontend_guards=secret_input.frontend_guards,
        antigravity_read_denies=secret_input.antigravity_read_denies,
        srt_by_platform=secret_input.srt_by_platform,
        home=home,
    )
    v_tpl = policy.verify_secret_read_denies(bad_tpl)
    check(
        any("sessions.json" in v.path and "permissions.deny" in v.surface for v in v_tpl),
        f"missing secret in settings.proposal.json permissions.deny is caught: {v_tpl[:3]}",
    )

    # 4. Drop harness-grants.json from antigravity guard_paths edit or put it in deny -> caught.
    mut_ag = {
        "deny": [*control_input.antigravity_guard["deny"], str(home / ".gemini/config/harness-grants.json")],
        "edit": [p for p in control_input.antigravity_guard["edit"] if "harness-grants.json" not in p],
    }
    bad_ag = policy.ControlAuditInput(
        template=control_input.template,
        policy_toml=control_input.policy_toml,
        policy_own=control_input.policy_own,
        daemon_kaimon_deny_write=control_input.daemon_kaimon_deny_write,
        kaimon_sbpl=control_input.kaimon_sbpl,
        kaimon_bwrap=control_input.kaimon_bwrap,
        srt_by_platform=control_input.srt_by_platform,
        antigravity_guard=mut_ag,
        antigravity_perm_deny=control_input.antigravity_perm_deny,
        omp_protected=control_input.omp_protected,
        home=home,
    )
    v_ag = policy.verify_control_write_denies(bad_ag)
    check(
        any("harness-grants.json" in v.path and "edit" in v.reason for v in v_ag)
        and any("harness-grants.json" in v.path and "deny" in v.reason for v in v_ag),
        f"misplaced harness-grants.json in antigravity guard_paths is caught: {v_ag[:4]}",
    )

    # 5. Drop tools.json from daemon.toml / SBPL / bwrap -> caught.
    bad_daemon = policy.ControlAuditInput(
        template=control_input.template,
        policy_toml=control_input.policy_toml,
        policy_own=control_input.policy_own,
        daemon_kaimon_deny_write=[p for p in control_input.daemon_kaimon_deny_write if "tools.json" not in p],
        kaimon_sbpl=control_input.kaimon_sbpl.replace("tools.json", "other.json"),
        kaimon_bwrap=[a for a in control_input.kaimon_bwrap if "tools.json" not in a],
        srt_by_platform=control_input.srt_by_platform,
        antigravity_guard=control_input.antigravity_guard,
        antigravity_perm_deny=control_input.antigravity_perm_deny,
        omp_protected=control_input.omp_protected,
        home=home,
    )
    v_dmn = policy.verify_control_write_denies(bad_daemon)
    surfaces = {v.surface for v in v_dmn if "tools.json" in v.path}
    check(
        {"sandbox/daemon.toml", "jobsandbox:darwin", "jobsandbox:linux"} <= surfaces,
        f"missing tools.json write-deny in daemon/SBPL/bwrap is caught: {surfaces}",
    )

    # 6. Drop models.yml from omp protected_paths -> caught.
    bad_omp = policy.ControlAuditInput(
        template=control_input.template,
        policy_toml=control_input.policy_toml,
        policy_own=control_input.policy_own,
        daemon_kaimon_deny_write=control_input.daemon_kaimon_deny_write,
        kaimon_sbpl=control_input.kaimon_sbpl,
        kaimon_bwrap=control_input.kaimon_bwrap,
        srt_by_platform=control_input.srt_by_platform,
        antigravity_guard=control_input.antigravity_guard,
        antigravity_perm_deny=control_input.antigravity_perm_deny,
        omp_protected=frozenset(p for p in control_input.omp_protected if not p.endswith("/models.yml")),
        home=home,
    )
    v_omp = policy.verify_control_write_denies(bad_omp)
    check(
        any("models.yml" in v.path and v.surface == "omp-guard" for v in v_omp),
        f"missing models.yml in omp protected_paths is caught: {v_omp[:3]}",
    )

    # 7. Drop mcp_config.json from antigravity own or deny_write -> caught.
    bad_own = policy.ControlAuditInput(
        template=control_input.template,
        policy_toml={
            **control_input.policy_toml,
            "antigravity": tuple(
                p for p in control_input.policy_toml["antigravity"] if "mcp_config.json" not in p
            ),
        },
        policy_own={
            **control_input.policy_own,
            "antigravity": tuple(
                p for p in control_input.policy_own["antigravity"] if "mcp_config.json" not in p
            ),
        },
        daemon_kaimon_deny_write=control_input.daemon_kaimon_deny_write,
        kaimon_sbpl=control_input.kaimon_sbpl,
        kaimon_bwrap=control_input.kaimon_bwrap,
        srt_by_platform=control_input.srt_by_platform,
        antigravity_guard=control_input.antigravity_guard,
        antigravity_perm_deny=control_input.antigravity_perm_deny,
        omp_protected=control_input.omp_protected,
        home=home,
    )
    v_own = policy.verify_control_write_denies(bad_own)
    check(
        any("mcp_config.json" in v.path and "deny_write" in v.reason for v in v_own)
        and any("mcp_config.json" in v.path and "own" in v.reason for v in v_own),
        f"missing mcp_config.json in antigravity policy own/deny_write is caught: {v_own[:4]}",
    )

    # 8. Drop mcp_config.json from antigravity darwin srt allowRead -> caught by read_only_own check.
    mut_ctrl_srt = copy.deepcopy(dict(control_input.srt_by_platform))
    agy_fs = cast("dict[str, list[object]]", mut_ctrl_srt["darwin"]["antigravity"]["filesystem"])
    agy_fs["allowRead"] = [p for p in agy_fs["allowRead"] if p != mcp]
    bad_own_srt = policy.ControlAuditInput(
        template=control_input.template,
        policy_toml=control_input.policy_toml,
        policy_own=control_input.policy_own,
        daemon_kaimon_deny_write=control_input.daemon_kaimon_deny_write,
        kaimon_sbpl=control_input.kaimon_sbpl,
        kaimon_bwrap=control_input.kaimon_bwrap,
        srt_by_platform=mut_ctrl_srt,
        antigravity_guard=control_input.antigravity_guard,
        antigravity_perm_deny=control_input.antigravity_perm_deny,
        omp_protected=control_input.omp_protected,
        home=home,
    )
    v_own_srt = policy.verify_control_write_denies(bad_own_srt)
    check(
        any("mcp_config.json" in v.path and "read_only_own" in v.reason for v in v_own_srt),
        f"missing mcp_config.json in antigravity srt allowRead is caught: {v_own_srt[:3]}",
    )

    # 9. omp write unwraps hashline header without passing raw `[` glob to path_list.
    hooks_dir = str(REPO / "hooks")
    sys.path.insert(0, hooks_dir)
    try:
        omp_guard = importlib.import_module("guard.frontends.omp")
        call = omp_guard.call_of("write", {"path": "[Notes/plan.md#1A2B]"}, str(home / "Research"), "main")
        check(
            call is not None and call.paths == ("Notes/plan.md",),
            f"omp write unwraps hashline header without keeping bracketed glob: {call}",
        )
    finally:
        sys.path.remove(hooks_dir)


def selftest() -> tuple[int, int]:
    """Run all policy unit and cross-frontend invariant cases: (cases, wrong)."""
    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  policy: {label}")

    _network_grant_cases(check)
    secret_input, control_input = _build_audit_inputs(pathlib.Path("/Users/example"))
    _real_invariant_cases(check, secret_input, control_input)
    _synthetic_drift_cases(check, secret_input, control_input)
    return total, wrong
