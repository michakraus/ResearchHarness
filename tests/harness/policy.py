"""The cases of `harness.policy`: canonical secret read-denies, immutable control-path
write-denies, Antigravity URL grant compilation, cross-frontend/OS-sandbox invariants (macOS and
Linux `srt` plus `jobsandbox`), and synthetic drift detection."""

import copy
import dataclasses
import importlib
import json
import pathlib
import re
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

DRIFTED_SECRET_COUNT = 6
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


def _as_str_dict(value: object) -> dict[str, str]:
    obj = _as_dict(value)
    if not all(isinstance(v, str) for v in obj.values()):
        raise TypeError("expected dict[str, str]")
    return cast("dict[str, str]", obj)


def _load_committed_opencode_permissions() -> tuple[dict[str, str], dict[str, str]]:
    """Parse committed `adapters/opencode/opencode.jsonc` and return `(permission.read,
    permission.edit)`."""
    raw = (REPO / "adapters" / "opencode" / "opencode.jsonc").read_text(encoding="utf-8")
    cleaned = re.sub(r"(?m)^\s*//.*$", "", raw).replace("{providers}", "")
    doc = _as_dict(jsonio.loads(cleaned, where="adapters/opencode/opencode.jsonc"))
    perm = _as_dict(doc["permission"])
    return _as_str_dict(perm["read"]), _as_str_dict(perm["edit"])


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
        omp_ad: Any = frontends.adapter("omp")
        agy_ad: Any = frontends.adapter("antigravity")

        opencode_read, opencode_edit = _load_committed_opencode_permissions()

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
                machine = sandbox.Machine(home, "/t", plat, (), opencode_dir=opencode_dir)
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
            daemon_kaimon_deny_write_files=daemon.kaimon.deny_write_files,
            kaimon_sbpl=kaimon_sbpl,
            kaimon_bwrap=kaimon_bwrap,
            srt_by_platform=srt_by_platform,
            antigravity_guard={
                "deny": _as_str_list(agy_guard_obj["deny"]),
                "edit": _as_str_list(agy_guard_obj["edit"]),
            },
            antigravity_perm_deny=list(cast("list[str]", agy_rules["deny"])),
            omp_protected=_load_omp_protected(home),
            opencode_edit=opencode_edit,
            omp_guard_edit=_as_str_list(omp_guard_obj["edit"]),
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
            "allow": [
                "Arxiv.org",
                "arxiv.org",
                "blocked.example",
                "sub.denied.example",
                "port.example",
                "parent.example",
                "wildparent.example",
            ],
            "fetch": ["hal.science", "drop-fetch.example", "fetchparent.example"],
            "deny": [
                "blocked.example",
                "*.denied.example",
                "drop-fetch.example",
                "port.example:443",
                "sub.port.example:443",
                "secret.parent.example",
                "*.WILDPARENT.example",
                "*.sub.fetchparent.example",
                "notport.example",
            ],
        }
    )
    check(
        compiled
        == [
            "read_url(Arxiv.org)",
            "execute_url(Arxiv.org)",
            "download_url(Arxiv.org)",
            "read_url(port.example)",
            "execute_url(port.example)",
            "download_url(port.example)",
            "read_url(parent.example)",
            "read_url(wildparent.example)",
            "read_url(hal.science)",
            "download_url(hal.science)",
            "read_url(fetchparent.example)",
        ],
        f"antigravity_network_grants filters portless denies, keeps port-scoped denies, deduplicates "
        f"case-insensitively preserving first casing, omits execute_url for fetch hosts, and withholds "
        f"execute_url/download_url for hosts with denied descendants: {compiled}",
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
        set(policy.DRIFTED_SECRETS) <= secret_paths and len(policy.DRIFTED_SECRETS) == DRIFTED_SECRET_COUNT,
        f"all {DRIFTED_SECRET_COUNT} drifted secrets are in SECRET_READ_DENIES: {policy.DRIFTED_SECRETS}",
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


def _synthetic_secret_drift_cases(
    check: CheckFn,
    secret_input: policy.SecretAuditInput,
) -> None:
    """Synthetic secret-read drift mutations must each be caught by `verify_secret_read_denies`."""
    home = secret_input.home
    mcp = str(home / ".gemini" / "config" / "mcp_config.json")

    # 1. Drop a secret from guard-paths.json -> violation reported.
    v_gp = policy.verify_secret_read_denies(
        dataclasses.replace(
            secret_input,
            guard_paths_deny=[p for p in secret_input.guard_paths_deny if "mcp_config.json" not in p],
        )
    )
    check(
        any("mcp_config.json" in v.path and v.surface == "guard-paths.json" for v in v_gp),
        f"missing secret in guard-paths.json is caught: {v_gp[:3]}",
    )

    # 2. Drop a secret from a non-owning frontend's linux srt denyRead -> violation reported.
    mut_srt = copy.deepcopy(dict(secret_input.srt_by_platform))
    linux_oc_fs = cast("dict[str, list[object]]", mut_srt["linux"]["opencode"]["filesystem"])
    linux_oc_fs["denyRead"] = [p for p in linux_oc_fs["denyRead"] if p != mcp]
    v_srt = policy.verify_secret_read_denies(dataclasses.replace(secret_input, srt_by_platform=mut_srt))
    check(
        any(v.frontend == "opencode" and "linux" in v.surface and "mcp_config.json" in v.path for v in v_srt),
        f"missing secret in linux opencode srt denyRead is caught: {v_srt[:3]}",
    )

    # 3. File secret covered only by `path/*` in srt denyRead -> caught (only directories allow `/*`).
    mut_glob_srt = copy.deepcopy(dict(secret_input.srt_by_platform))
    darwin_oc_fs = cast("dict[str, list[object]]", mut_glob_srt["darwin"]["opencode"]["filesystem"])
    darwin_oc_fs["denyRead"] = [f"{mcp}/*" if p == mcp else p for p in darwin_oc_fs["denyRead"]]
    v_glob_srt = policy.verify_secret_read_denies(
        dataclasses.replace(secret_input, srt_by_platform=mut_glob_srt)
    )
    check(
        any(
            v.frontend == "opencode" and v.surface == "srt:darwin" and "mcp_config.json" in v.path
            for v in v_glob_srt
        ),
        f"file secret with descendant-only /* denyRead is caught: {v_glob_srt[:3]}",
    )

    # 4. Drop a secret from settings.proposal.json permissions.deny -> violation reported.
    mut_tpl = copy.deepcopy(dict(secret_input.template))
    perms = cast("dict[str, list[str]]", mut_tpl["permissions"])
    perms["deny"] = [r for r in perms["deny"] if "sessions.json" not in r]
    v_tpl = policy.verify_secret_read_denies(dataclasses.replace(secret_input, template=mut_tpl))
    check(
        any("sessions.json" in v.path and "permissions.deny" in v.surface for v in v_tpl),
        f"missing secret in settings.proposal.json permissions.deny is caught: {v_tpl[:3]}",
    )

    # 5. Drop a secret or flip mode="allow" in settings.proposal.json sandbox.credentials.files -> caught.
    mut_creds_drop = copy.deepcopy(dict(secret_input.template))
    sbox_drop = cast("dict[str, dict[str, list[dict[str, str]]]]", mut_creds_drop["sandbox"])
    sbox_drop["credentials"]["files"] = [
        e for e in sbox_drop["credentials"]["files"] if e.get("path") != "~/.gemini/config/mcp_config.json"
    ]
    v_creds_drop = policy.verify_secret_read_denies(
        dataclasses.replace(secret_input, template=mut_creds_drop)
    )
    check(
        any("mcp_config.json" in v.path and "credentials.files" in v.surface for v in v_creds_drop),
        f"missing secret in sandbox.credentials.files is caught: {v_creds_drop[:3]}",
    )

    mut_creds_allow = copy.deepcopy(dict(secret_input.template))
    sbox_allow = cast("dict[str, dict[str, list[dict[str, str]]]]", mut_creds_allow["sandbox"])
    for entry in sbox_allow["credentials"]["files"]:
        if entry.get("path") == "~/.gemini/config/mcp_config.json":
            entry["mode"] = "allow"
    v_creds_allow = policy.verify_secret_read_denies(
        dataclasses.replace(secret_input, template=mut_creds_allow)
    )
    check(
        any("mcp_config.json" in v.path and "credentials.files" in v.surface for v in v_creds_allow),
        f"credentials.files entry with mode='allow' is caught: {v_creds_allow[:3]}",
    )

    # 6. Drop a secret from opencode_read, frontend_guards["omp"], or antigravity_read_denies -> caught.
    mut_oc_read = {k: v for k, v in secret_input.opencode_read.items() if "mcp_config.json" not in k}
    v_oc_read = policy.verify_secret_read_denies(dataclasses.replace(secret_input, opencode_read=mut_oc_read))
    check(
        any(v.surface == "opencode.jsonc" and "mcp_config.json" in v.path for v in v_oc_read),
        f"missing secret in opencode.jsonc permission.read is caught: {v_oc_read[:3]}",
    )

    mut_fg = {
        **secret_input.frontend_guards,
        "omp": [p for p in secret_input.frontend_guards["omp"] if "mcp_config.json" not in p],
    }
    v_fg = policy.verify_secret_read_denies(dataclasses.replace(secret_input, frontend_guards=mut_fg))
    check(
        any(v.frontend == "omp" and v.surface == "omp-guard" and "mcp_config.json" in v.path for v in v_fg),
        f"missing secret in omp guard deny is caught: {v_fg[:3]}",
    )

    mut_agy_read = [r for r in secret_input.antigravity_read_denies if "mcp_config.json" not in r]
    v_agy_read = policy.verify_secret_read_denies(
        dataclasses.replace(secret_input, antigravity_read_denies=mut_agy_read)
    )
    check(
        any(
            v.frontend == "antigravity"
            and v.surface == "antigravity-permissions"
            and "mcp_config.json" in v.path
            for v in v_agy_read
        ),
        f"missing read_file secret in antigravity permissions is caught: {v_agy_read[:3]}",
    )


def _synthetic_control_drift_cases(
    check: CheckFn,
    control_input: policy.ControlAuditInput,
) -> None:
    """Synthetic control-write drift mutations must each be caught by `verify_control_write_denies`."""
    home = control_input.home
    mcp = str(home / ".gemini" / "config" / "mcp_config.json")
    tools = str(home / "Research" / ".kaimon" / "tools.json")

    # 1. Misplaced harness-grants.json in antigravity guard_paths -> caught.
    mut_ag = {
        "deny": [*control_input.antigravity_guard["deny"], str(home / ".gemini/config/harness-grants.json")],
        "edit": [p for p in control_input.antigravity_guard["edit"] if "harness-grants.json" not in p],
    }
    v_ag = policy.verify_control_write_denies(dataclasses.replace(control_input, antigravity_guard=mut_ag))
    check(
        any("harness-grants.json" in v.path and "edit" in v.reason for v in v_ag)
        and any("harness-grants.json" in v.path and "deny" in v.reason for v in v_ag),
        f"misplaced harness-grants.json in antigravity guard_paths is caught: {v_ag[:4]}",
    )

    # 2. Missing write_file(harness-grants.json) in antigravity_perm_deny -> caught.
    v_ag_perm = policy.verify_control_write_denies(
        dataclasses.replace(
            control_input,
            antigravity_perm_deny=[
                r for r in control_input.antigravity_perm_deny if "harness-grants.json" not in r
            ],
        )
    )
    check(
        any(v.surface == "antigravity-permissions" and "harness-grants.json" in v.path for v in v_ag_perm),
        f"missing harness-grants.json write_file deny in antigravity permissions is caught: {v_ag_perm[:3]}",
    )

    # 3. Drop tools.json from daemon.toml deny_write_files, SBPL literal, or post-write bwrap -> caught.
    # Also ensure a pre-write --ro-bind-try before --bind-try Research does NOT satisfy bwrap check.
    pre_write_bwrap = [
        "--ro-bind-try",
        tools,
        tools,
        *[a for a in control_input.kaimon_bwrap if tools not in a],
    ]
    bad_daemon = dataclasses.replace(
        control_input,
        daemon_kaimon_deny_write_files=[
            p for p in control_input.daemon_kaimon_deny_write_files if "tools.json" not in p
        ],
        kaimon_sbpl=control_input.kaimon_sbpl.replace(f'(literal "{tools}")', f'(subpath "{tools}")'),
        kaimon_bwrap=pre_write_bwrap,
    )
    v_dmn = policy.verify_control_write_denies(bad_daemon)
    surfaces = {v.surface for v in v_dmn if "tools.json" in v.path}
    check(
        {"sandbox/daemon.toml", "jobsandbox:darwin", "jobsandbox:linux"} <= surfaces,
        f"missing/wrong tools.json deny in daemon deny_write_files, SBPL literal, or post-write bwrap "
        f"is caught: {surfaces}",
    )

    # 4. Drop tools.json from opencode_edit, omp_guard_edit, or antigravity shared edit/perm -> caught.
    bad_shared = dataclasses.replace(
        control_input,
        opencode_edit={k: v for k, v in control_input.opencode_edit.items() if "tools.json" not in k},
        omp_guard_edit=[p for p in control_input.omp_guard_edit if "tools.json" not in p],
        antigravity_guard={
            **control_input.antigravity_guard,
            "edit": [p for p in control_input.antigravity_guard["edit"] if "tools.json" not in p],
        },
        antigravity_perm_deny=[r for r in control_input.antigravity_perm_deny if "tools.json" not in r],
    )
    v_shared = policy.verify_control_write_denies(bad_shared)
    shared_surfaces = {v.surface for v in v_shared if "tools.json" in v.path}
    check(
        {"opencode.jsonc", "omp-guard", "antigravity-guard", "antigravity-permissions"} <= shared_surfaces,
        f"missing shared tools.json write-deny in frontend guards is caught: {shared_surfaces}",
    )

    # 5. Drop models.yml from omp protected_paths -> caught.
    v_omp = policy.verify_control_write_denies(
        dataclasses.replace(
            control_input,
            omp_protected=frozenset(p for p in control_input.omp_protected if not p.endswith("/models.yml")),
        )
    )
    check(
        any("models.yml" in v.path and v.surface == "omp-guard" for v in v_omp),
        f"missing models.yml in omp protected_paths is caught: {v_omp[:3]}",
    )

    # 6. Drop mcp_config.json from antigravity own or deny_write -> caught.
    bad_own = dataclasses.replace(
        control_input,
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
    )
    v_own = policy.verify_control_write_denies(bad_own)
    check(
        any("mcp_config.json" in v.path and "deny_write" in v.reason for v in v_own)
        and any("mcp_config.json" in v.path and "own" in v.reason for v in v_own),
        f"missing mcp_config.json in antigravity policy own/deny_write is caught: {v_own[:4]}",
    )

    # 7. Drop mcp_config.json from darwin allowRead, plain/literal denyWrite, or linux denyWrite.
    mut_ctrl_srt = copy.deepcopy(dict(control_input.srt_by_platform))
    agy_fs = cast("dict[str, list[object]]", mut_ctrl_srt["darwin"]["antigravity"]["filesystem"])
    agy_fs["allowRead"] = [p for p in agy_fs["allowRead"] if p != mcp]
    v_own_srt = policy.verify_control_write_denies(
        dataclasses.replace(control_input, srt_by_platform=mut_ctrl_srt)
    )
    check(
        any("mcp_config.json" in v.path and "read_only_own" in v.reason for v in v_own_srt),
        f"missing mcp_config.json in antigravity srt allowRead is caught: {v_own_srt[:3]}",
    )

    for label, drop_item in (("plain", mcp), ("literal", {"path": mcp, "literal": True})):
        mut_ro = copy.deepcopy(dict(control_input.srt_by_platform))
        ro_fs = cast("dict[str, list[object]]", mut_ro["darwin"]["antigravity"]["filesystem"])
        ro_fs["denyWrite"] = [e for e in ro_fs["denyWrite"] if e != drop_item]
        v_ro = policy.verify_control_write_denies(dataclasses.replace(control_input, srt_by_platform=mut_ro))
        check(
            any("mcp_config.json" in v.path and "plain and literal" in v.reason for v in v_ro),
            f"dropping {label} mcp_config.json denyWrite entry is caught: {v_ro[:3]}",
        )

    mut_linux_ctrl = copy.deepcopy(dict(control_input.srt_by_platform))
    linux_agy_fs = cast("dict[str, list[object]]", mut_linux_ctrl["linux"]["antigravity"]["filesystem"])
    linux_agy_fs["denyWrite"] = [
        e for e in linux_agy_fs["denyWrite"] if e not in (mcp, {"path": mcp, "literal": True})
    ]
    v_linux_ctrl = policy.verify_control_write_denies(
        dataclasses.replace(control_input, srt_by_platform=mut_linux_ctrl)
    )
    check(
        any(v.surface == "srt:linux" and "mcp_config.json" in v.path for v in v_linux_ctrl),
        f"missing linux antigravity srt denyWrite is caught: {v_linux_ctrl[:3]}",
    )

    # 8. Non-owning frontend allowWrite covering ancestor or descendant of a protected control path.
    for label, grant, want_path in (
        ("ancestor", str(home / ".gemini"), "~/.gemini/config/hooks.json"),
        ("descendant", str(home / ".gemini" / "config" / "hooks" / "sub"), "~/.gemini/config/hooks"),
    ):
        mut_nonowner = copy.deepcopy(dict(control_input.srt_by_platform))
        cl_fs = cast("dict[str, list[object]]", mut_nonowner["darwin"]["claude"]["filesystem"])
        cl_fs["allowWrite"].append(grant)
        v_no = policy.verify_control_write_denies(
            dataclasses.replace(control_input, srt_by_platform=mut_nonowner)
        )
        check(
            any(v.frontend == "claude" and v.path == want_path for v in v_no),
            f"non-owning claude srt {label} allowWrite without denyWrite is caught: {v_no[:3]}",
        )


def _omp_write_path_cases(check: CheckFn, home: pathlib.Path) -> None:
    """`omp` `write` unwraps hashline headers without passing `[` as a glob, while checking raw
    literal bracketed paths against `protect_write`, `deny`, `edit`, and `ask`."""
    hooks_dir = str(REPO / "hooks")
    sys.path.insert(0, hooks_dir)
    try:
        omp_guard = importlib.import_module("guard.frontends.omp")
        pl = importlib.import_module("guard.path_list")
        contract = importlib.import_module("guard.contract")
        research = str(home / "Research")
        call = omp_guard.call_of("write", {"path": "[Notes/plan.md#1A2B]"}, research, "main")
        check(
            call is not None and call.paths == ("Notes/plan.md",),
            f"omp write unwraps hashline header without keeping bracketed glob: {call}",
        )

        def mk(glob: str) -> tuple[str, object, str]:
            return (glob, pl.rule(glob), pl.literal_prefix(glob).lower())

        custom_lists = pl.Lists(
            deny=(mk(f"{research}/[secret.txt]"),),
            edit=(mk(f"{research}/[locked.txt]"),),
            ask=(mk(f"{research}/[ask.txt]"),),
            allow=(mk(f"{research}/Notes/**"),),
            reading=omp_guard.READING,
        )
        no_allow_lists = pl.Lists(
            custom_lists.deny, custom_lists.edit, custom_lists.ask, None, omp_guard.READING
        )

        def run_decide(path: str, cwd: str | None = research, *, use_allow: bool = True) -> Any:
            payload = {"event": {"toolName": "write", "input": {"path": path}}, "cwd": cwd}
            active = custom_lists if use_allow else no_allow_lists
            with (
                mock.patch.object(omp_guard.launcher, "outside", return_value=contract.PASS),
                mock.patch.object(omp_guard, "lists", return_value=active),
            ):
                return omp_guard.decide(json.dumps(payload).encode())

        v_ok = run_decide("[Notes/plan.md#1A2B]", use_allow=True)
        v_deny = run_decide("[secret.txt]", use_allow=False)
        v_edit = run_decide("[locked.txt]", use_allow=False)
        v_ask = run_decide("[ask.txt]", use_allow=False)
        v_nocwd = run_decide("[secret.txt]", cwd=None, use_allow=False)
        check(
            v_ok.decision == "pass"
            and v_deny.decision == "deny"
            and v_edit.decision == "deny"
            and v_ask.decision == "ask"
            and v_nocwd.decision == "deny",
            f"omp decide passes hashline write under allow and enforces raw literal deny/edit/ask/needs_cwd: "
            f"{(v_ok.decision, v_deny.decision, v_edit.decision, v_ask.decision, v_nocwd.decision)}",
        )
        with tempfile.TemporaryDirectory(prefix="omp-raw-link-") as td:
            d = pathlib.Path(td).resolve()
            agent = d / "agent"
            agent.mkdir()
            (agent / "models.yml").write_text("x: 1\n", encoding="utf-8")
            (d / "[link.yml]").symlink_to(agent / "models.yml")
            empty_lists = pl.Lists((), (), (), None, omp_guard.READING)
            with (
                mock.patch.object(omp_guard, "INSTALLED", agent),
                mock.patch.object(omp_guard, "agent_dir", return_value=str(agent)),
                mock.patch.object(omp_guard.launcher, "outside", return_value=contract.PASS),
                mock.patch.object(omp_guard, "lists", return_value=empty_lists),
            ):
                omp_guard.protected_paths.cache_clear()
                try:
                    link_payload = {
                        "event": {"toolName": "write", "input": {"path": "[link.yml]"}},
                        "cwd": str(d),
                    }
                    v_link = omp_guard.decide(json.dumps(link_payload).encode())
                finally:
                    omp_guard.protected_paths.cache_clear()
            check(
                v_link.decision == "deny" and "enforcement path" in v_link.reason,
                f"omp decide catches symlinked raw bracketed write path via protect_write: {v_link}",
            )
    finally:
        sys.path.remove(hooks_dir)


def _synthetic_drift_cases(
    check: CheckFn,
    secret_input: policy.SecretAuditInput,
    control_input: policy.ControlAuditInput,
) -> None:
    """Synthetic drift mutations must each be caught by `verify_secret_read_denies` and
    `verify_control_write_denies` (kills MU8)."""
    _synthetic_secret_drift_cases(check, secret_input)
    _synthetic_control_drift_cases(check, control_input)
    _omp_write_path_cases(check, secret_input.home)


def selftest() -> tuple[int, int]:
    """Run all policy unit and cross-frontend invariant cases: (cases, wrong)."""
    total = wrong = 0

    def check(ok: object, label: str) -> None:
        nonlocal total, wrong
        total += 1
        wrong += not ok
        print(f"{'ok ' if ok else 'BAD'}  policy: {label}")

    _network_grant_cases(check)
    secret_input, control_input = _build_audit_inputs(pathlib.Path("/home/example"))
    _real_invariant_cases(check, secret_input, control_input)
    _synthetic_drift_cases(check, secret_input, control_input)
    return total, wrong
