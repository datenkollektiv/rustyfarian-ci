#!/usr/bin/env python3
"""Prototype of the rustyfarian wave check (conventions/wave.md).

`check` covers W01-W04 and W06-W11, `canary` covers W13; W05, W12 and W14 are the skill's.

    wave-check.py check  [--repo DIR] [--waves DIR] [--wave NAME] [--release]
    wave-check.py canary [--waves DIR] [--wave NAME] [--patch CRATE=PATH ...] [--keep DIR]

`check` reads files only: no cargo, no network, nothing is written.
`canary` runs `cargo generate-lockfile` and `cargo metadata` on a scratch crate in a temp directory (needs the network).
The waves directory defaults to $RUSTYFARIAN_CI/conventions/waves, else the one next to this script.
Python 3.11+ (tomllib), standard library only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

if sys.version_info < (3, 11):
    sys.exit("wave-check: needs Python 3.11+ (tomllib)")
import tomllib

SKIP_DIRS = {"target", "tmp", "vendor", "node_modules", ".git", ".claude"}
DEP_TABLES = ("dependencies", "dev-dependencies", "build-dependencies")
REQ = re.compile(r"^(=|\^)?\s*(\d+)(?:\.(\d+))?(?:\.(\d+))?(-[0-9A-Za-z.-]+)?$")


# --- requirements ---------------------------------------------------------


@dataclass(frozen=True)
class Req:
    exact: bool
    parts: tuple[int | None, int | None, int | None]
    pre: str

    @property
    def floor(self) -> tuple[int, int, int]:
        return tuple(p or 0 for p in self.parts)  # type: ignore[return-value]

    @property
    def line(self) -> tuple[int, ...]:
        """The semver-compatible line: 1.x -> (1,), 0.9.x -> (0, 9), 0.0.3 -> (0, 0, 3)."""
        major, minor, patch = self.parts
        if major:
            return (major,)
        if minor is None:
            return (0,)
        if minor:
            return (0, minor)
        return (0, 0) if patch is None else (0, 0, patch)

    def in_line_of(self, other: "Req") -> bool:
        mine = self.floor
        return mine[: len(other.line)] == other.line and mine >= other.floor


def parse_req(text: str) -> Req | None:
    m = REQ.match(text.strip())
    if not m:
        return None
    op, major, minor, patch, pre = m.groups()
    parts = (int(major), None if minor is None else int(minor), None if patch is None else int(patch))
    return Req(op == "=", parts, pre or "")


def compare(wave: Req, repo: Req) -> str | None:
    """None when the repo requirement agrees with the wave, else the reason."""
    if wave.exact:
        if not repo.exact or repo.floor != wave.floor or repo.pre != wave.pre:
            return "the wave pins it exactly"
        return None
    if repo.pre and not wave.pre:
        return "pre-release outside the wave"
    if repo.floor[: len(wave.line)] != wave.line:
        return "another semver line"
    if repo.floor < wave.floor:
        return "minimum below the wave's"
    return None


# --- findings -------------------------------------------------------------


@dataclass
class Finding:
    check: str
    level: str  # fail | warn
    where: str
    text: str


class Report:
    def __init__(self) -> None:
        self.findings: list[Finding] = []

    def fail(self, check: str, where: str, text: str) -> None:
        self.findings.append(Finding(check, "fail", where, text))

    def warn(self, check: str, where: str, text: str) -> None:
        self.findings.append(Finding(check, "warn", where, text))

    def finish(self, title: str) -> int:
        fails = [f for f in self.findings if f.level == "fail"]
        warns = [f for f in self.findings if f.level == "warn"]
        gha = os.environ.get("GITHUB_ACTIONS") == "true"
        print(title)
        for f in sorted(self.findings, key=lambda f: (f.check, f.where)):
            print(f"  {f.check} {f.level:4} {f.where}: {f.text}")
            if gha:
                path, _, line = f.where.partition(":")
                kind = "error" if f.level == "fail" else "warning"
                loc = f"file={path},line={line}" if line.isdigit() else f"file={path}"
                print(f"::{kind} {loc},title=wave {f.check}::{f.text}")
        print(f"  {len(fails)} failed, {len(warns)} warnings")
        return 1 if fails else 0


# --- waves ----------------------------------------------------------------


def waves_dir(arg: str | None) -> Path:
    if arg:
        return Path(arg)
    ci = os.environ.get("RUSTYFARIAN_CI")
    base = Path(ci) if ci else Path(__file__).resolve().parent.parent
    return base / "conventions" / "waves"


def load_waves(directory: Path) -> dict[str, dict]:
    waves = {p.stem: tomllib.loads(p.read_text()) for p in sorted(directory.glob("*.toml"))}
    if not waves:
        sys.exit(f"wave-check: no wave files in {directory}; set RUSTYFARIAN_CI or pass --waves")
    for name, wave in waves.items():
        if wave.get("wave", {}).get("name") != name:
            sys.exit(f"wave-check: {directory / (name + '.toml')}: [wave] name must be '{name}'")
    return waves


def current_wave(waves: dict[str, dict]) -> str:
    """Names sort by date; the newest wave that is not a draft is current."""
    released = [n for n, w in waves.items() if w["wave"].get("status") != "draft"]
    return max(released or waves)


def one_copy(wave: dict) -> set[str]:
    """Crates that must resolve to a single version: the listed stack crates and every family crate."""
    return set(wave.get("resolve", {}).get("one-copy", [])) | set(wave.get("family", {}))


def wave_reqs(wave: dict) -> dict[str, Req]:
    reqs = {}
    for table in ("stack", "family"):
        for crate, text in wave.get(table, {}).items():
            req = parse_req(text)
            if req is None:
                sys.exit(f"wave-check: wave {wave['wave']['name']}: unsupported requirement {crate} = \"{text}\"")
            reqs[crate] = req
    return reqs


# --- repo files -----------------------------------------------------------


def repo_files(repo: Path) -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), "ls-files"], capture_output=True, text=True, check=True
        ).stdout.splitlines()
        if out:
            return [repo / line for line in out if (repo / line).is_file()]
    except (OSError, subprocess.CalledProcessError):
        pass
    return [
        p for p in repo.rglob("*") if p.is_file() and not SKIP_DIRS.intersection(p.relative_to(repo).parts)
    ]


def find_line(text: str, crate: str, needle: str = "") -> int:
    """Line of the dependency entry; prefers the entry that carries `needle`."""
    pattern = re.compile(rf'^\s*"?{re.escape(crate)}"?\s*(=|\.)|^\s*\[.*dependencies\.{re.escape(crate)}\]')
    hits = [i for i, line in enumerate(text.splitlines(), 1) if pattern.search(line)]
    lines = text.splitlines()
    for i in hits:
        if needle and needle in lines[i - 1]:
            return i
    return hits[0] if hits else 0


def justified(text: str, line: int) -> bool:
    """`# wave-pin: <reason>` on the entry's line or in the comment lines directly above it."""
    lines = text.splitlines()
    i = line - 1
    if i < 0 or i >= len(lines):
        return False
    if re.search(r"#\s*wave-pin:\s*\S", lines[i]):
        return True
    i -= 1
    while i >= 0 and lines[i].lstrip().startswith("#"):
        if re.search(r"#\s*wave-pin:\s*\S", lines[i]):
            return True
        i -= 1
    return False


def dep_entries(doc: dict):
    """Yield (table label, crate, spec) for every dependency table of a manifest."""
    for table in DEP_TABLES:
        for name, spec in doc.get(table, {}).items():
            yield table, name, spec
    for name, spec in doc.get("workspace", {}).get("dependencies", {}).items():
        yield "workspace.dependencies", name, spec
    for target, tables in doc.get("target", {}).items():
        for table in DEP_TABLES:
            for name, spec in tables.get(table, {}).items():
                yield f"target.{target}.{table}", name, spec


def check_manifest(rep: Report, repo: Path, path: Path, reqs: dict[str, Req], ws_version: str | None) -> None:
    rel = str(path.relative_to(repo))
    text = path.read_text()
    try:
        doc = tomllib.loads(text)
    except tomllib.TOMLDecodeError as err:
        rep.fail("W02", rel, f"unreadable manifest: {err}")
        return

    for _table, name, spec in dep_entries(doc):
        crate = spec.get("package", name) if isinstance(spec, dict) else name
        if crate not in reqs:
            continue
        check = "W03" if crate in FAMILY else "W02"
        wave = reqs[crate]
        if isinstance(spec, dict):
            if spec.get("workspace"):
                continue  # judged where the workspace declares it
            if "git" in spec:
                rep.fail("W10", f"{rel}:{find_line(text, name)}", f"{crate} comes from git, not from the wave")
                continue
            version = spec.get("version")
            if version is None:
                continue  # a path dependency on the repo's own crate; its version is checked below
        else:
            version = spec
        where = f"{rel}:{find_line(text, name, version)}"
        req = parse_req(version)
        if req is None:
            rep.fail(check, where, f'{crate} = "{version}": use a caret or an exact requirement (wave: "{show(wave)}")')
            continue
        reason = compare(wave, req)
        if reason:
            rep.fail(check, where, f'{crate} = "{version}", wave has "{show(wave)}": {reason}')
        elif req.exact and not wave.exact and not justified(text, find_line(text, name, version)):
            rep.fail("W04", where, f'{crate} = "{version}" is an exact pin the wave does not make; add `# wave-pin: <reason>`')

    for section in ("patch", "replace"):
        tables = doc.get(section, {})
        sources = tables.values() if section == "patch" else [tables]
        for source in sources:
            for name in source:
                if name in reqs:
                    rep.fail("W10", f"{rel}:{find_line(text, name)}", f"[{section}] overrides {name}")

    package = doc.get("package", {})
    name = package.get("name")
    if name in FAMILY:
        version = package.get("version")
        if isinstance(version, dict):
            version = ws_version
        own = parse_req(version or "")
        if own is None or not own.in_line_of(reqs[name]):
            rep.fail("W03", rel, f'{name} is version {version}, wave has "{show(reqs[name])}"')


def show(req: Req) -> str:
    text = ".".join(str(p) for p in req.parts if p is not None) + req.pre
    return ("=" if req.exact else "") + text


def check_lock(rep: Report, repo: Path, path: Path, single: set[str]) -> None:
    versions: dict[str, set[str]] = {}
    for pkg in tomllib.loads(path.read_text()).get("package", []):
        if pkg["name"] in single:
            versions.setdefault(pkg["name"], set()).add(pkg["version"])
    for crate, seen in sorted(versions.items()):
        if len(seen) > 1:
            rep.fail("W09", str(path.relative_to(repo)), f"{crate} is locked {len(seen)} times: {', '.join(sorted(seen))}")


def check_pins(rep: Report, repo: Path, files: list[Path], wave: dict) -> None:
    toolchain = wave.get("toolchain", {})
    tools = wave.get("tools", {})
    idf, esp = toolchain.get("esp-idf"), toolchain.get("esp")

    def scan(path: Path, pattern: str, want: str | None, check: str, what: str) -> None:
        if want is None:
            return
        rel = str(path.relative_to(repo))
        for i, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            for m in re.finditer(pattern, line):
                if m.group(1) != want:
                    rep.fail(check, f"{rel}:{i}", f"{what} is {m.group(1)}, wave has {want}")

    for path in files:
        rel = path.relative_to(repo)
        if rel.parts[-2:] == (".cargo", "config.toml"):
            try:
                env = tomllib.loads(path.read_text()).get("env", {})
            except tomllib.TOMLDecodeError:
                continue
            value = env.get("ESP_IDF_VERSION")
            value = value.get("value") if isinstance(value, dict) else value
            if value is not None and idf and value != idf:
                rep.fail("W06", str(rel), f"ESP_IDF_VERSION is {value}, wave has {idf}")
        in_workflows = rel.parts[:2] == (".github", "workflows")
        if in_workflows:
            scan(path, r'\b(?:ESP_)?IDF_VERSION:\s*"?([^"\s#]+)', idf, "W06", "the ESP-IDF version")
            scan(path, r'\bXTENSA_VERSION:\s*"?([^"\s#]+)', esp, "W07", "the esp toolchain")
        if in_workflows or rel.name == "justfile":
            scan(path, r"rustyfarian-ci[^\s\"'@]*@(v[0-9][0-9.]*)", tools.get("ci"), "W08", "the rustyfarian-ci pin")
        if rel.name == "justfile":
            scan(path, r"rustyfarian-bench(?:\.git)?@(v[0-9][0-9.]*)", tools.get("bench"), "W08", "the rustyfarian-bench pin")
            scan(path, r"rustyfarian-cli\s+\"?(v[0-9][0-9.]*)", tools.get("cli"), "W08", "the rustyfarian-cli pin")
            scan(path, r"^cli_version\s*:=\s*\"(v[0-9][0-9.]*)\"", tools.get("cli"), "W08", "the rustyfarian-cli pin")


FAMILY: set[str] = set()


def cmd_check(args: argparse.Namespace) -> int:
    repo = Path(args.repo).resolve()
    waves = load_waves(waves_dir(args.waves))
    rep = Report()

    root = repo / "Cargo.toml"
    root_doc = tomllib.loads(root.read_text()) if root.is_file() else {}
    workspace = root_doc.get("workspace", {})
    declared = (
        workspace.get("metadata", {}).get("rustyfarian", {}).get("wave")
        or root_doc.get("package", {}).get("metadata", {}).get("rustyfarian", {}).get("wave")
    )
    name = args.wave or declared
    current = current_wave(waves)
    if declared is None:
        text = "no `[workspace.metadata.rustyfarian] wave = \"<name>\"` in the root Cargo.toml"
        if args.wave:
            rep.warn("W01", "Cargo.toml", f"{text}; checked against --wave {args.wave}")
        else:
            rep.fail("W01", "Cargo.toml", text)
            return rep.finish(f"wave check: {repo.name}")
    if name not in waves:
        rep.fail("W01", "Cargo.toml", f"wave '{name}' has no file in {waves_dir(args.waves)}")
        return rep.finish(f"wave check: {repo.name}")
    if args.release and waves[name]["wave"].get("status") == "draft":
        rep.fail("W11", "Cargo.toml", f"wave {name} is a draft; nothing releases on a draft")
    elif name != current:
        report = rep.fail if args.release else rep.warn
        report("W11", "Cargo.toml", f"on wave {name}, current is {current}")

    wave = waves[name]
    reqs = wave_reqs(wave)
    FAMILY.update(wave.get("family", {}))
    files = repo_files(repo)
    ws_version = workspace.get("package", {}).get("version")
    for path in files:
        if path.name == "Cargo.toml":
            check_manifest(rep, repo, path, reqs, ws_version)
        elif path.name == "Cargo.lock":
            check_lock(rep, repo, path, one_copy(wave))
    check_pins(rep, repo, files, wave)
    return rep.finish(f"wave check: {repo.name} against {name}" + (" (release gate)" if args.release else ""))


# --- canary ---------------------------------------------------------------


def cmd_canary(args: argparse.Namespace) -> int:
    waves = load_waves(waves_dir(args.waves))
    name = args.wave or current_wave(waves)
    wave = waves[name]
    reqs = wave_reqs(wave)
    family = wave.get("family", {})
    single = one_copy(wave)
    patches = dict(p.split("=", 1) for p in args.patch)
    rep = Report()

    scratch = Path(args.keep) if args.keep else Path(tempfile.mkdtemp(prefix="wave-canary-"))
    manifest, lock = scratch / "Cargo.toml", scratch / "Cargo.lock"
    (scratch / "src").mkdir(parents=True, exist_ok=True)
    (scratch / "src" / "lib.rs").write_text("")

    def resolve(features: dict[str, list[str]]) -> subprocess.CompletedProcess:
        lines = ["[package]", 'name = "wave-canary"', 'version = "0.0.0"', 'edition = "2021"', "publish = false"]
        lines += ["", "[dependencies]"]
        # `*` asks for the latest published version of every family crate, as a new consumer would get.
        for crate in sorted(family):
            wanted = ", ".join(f'"{f}"' for f in features.get(crate, []))
            lines.append(f'{crate} = {{ version = "*", features = [{wanted}] }}')
        if patches:
            lines += ["", "[patch.crates-io]"]
            lines += [f'{crate} = {{ path = "{Path(path).resolve()}" }}' for crate, path in sorted(patches.items())]
        manifest.write_text("\n".join(lines) + "\n")
        lock.unlink(missing_ok=True)
        return subprocess.run(
            ["cargo", "generate-lockfile", "--manifest-path", str(manifest)], capture_output=True, text=True
        )

    # Pass 1 finds the versions; pass 2 turns on every feature of every family crate, because a
    # lockfile leaves out optional dependencies nobody enabled. Resolution ignores that chip
    # features exclude each other at compile time. `cargo metadata` downloads the crates once.
    run = resolve({})
    if run.returncode == 0:
        meta = subprocess.run(
            ["cargo", "metadata", "--format-version", "1", "--manifest-path", str(manifest)],
            capture_output=True, text=True,
        )
        if meta.returncode != 0:
            rep.fail("W13", "wave-canary", "cargo metadata failed:\n" + meta.stderr.strip())
            return rep.finish(f"wave canary: {name}")
        features: dict[str, list[str]] = {}
        newest: dict[str, tuple] = {}
        for pkg in json.loads(meta.stdout)["packages"]:
            if pkg["name"] not in family:
                continue
            rank = (pkg["source"] is None, tuple(int(n) for n in re.findall(r"\d+", pkg["version"])[:3]))
            if rank > newest.get(pkg["name"], ((False, ()))):
                newest[pkg["name"]] = rank
                features[pkg["name"]] = sorted(pkg["features"])
        run = resolve(features)
    if run.returncode != 0:
        rep.fail("W13", "wave-canary", "the family does not resolve at all:\n" + run.stderr.strip())
        return rep.finish(f"wave canary: {name}")

    packages = tomllib.loads(lock.read_text())["package"]
    locked: dict[str, set[str]] = {}
    for pkg in packages:
        if pkg["name"] in single:
            locked.setdefault(pkg["name"], set()).add(pkg["version"])

    def users(crate: str, version: str) -> str:
        """Who asks for this copy; a duplicated crate is named `<crate> <version>` in the lockfile."""
        names = sorted(
            f"{p['name']} {p['version']}" for p in packages
            if p["name"] != "wave-canary" and f"{crate} {version}" in p.get("dependencies", [])
        )
        return f" (required by {', '.join(names)})" if names else ""

    for crate in sorted(locked):
        want = reqs.get(crate)
        off = []
        for version in sorted(locked[crate]):
            got = parse_req(version)
            if want and (got is None or compare(want, Req(want.exact, got.parts, got.pre))):
                off.append(f"{version}{users(crate, version)}")
        if len(locked[crate]) > 1:
            rep.fail("W13", crate, f"{len(locked[crate])} copies: {', '.join(sorted(locked[crate]))}; off the wave: {'; '.join(off) or 'none'}")
        elif off:
            rep.fail("W13", crate, f'resolved {off[0]}, wave has "{show(want)}"')
    for crate in sorted(set(family) - set(locked)):
        rep.fail("W13", crate, "not in the resolved graph")
    code = rep.finish(f"wave canary: {name}, {len(family)} family crates, lockfile in {scratch}")
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="check one repo against its wave (files only)")
    check.add_argument("--repo", default=".")
    check.add_argument("--waves")
    check.add_argument("--wave", help="check against this wave instead of the declared one")
    check.add_argument("--release", action="store_true", help="release gate: a wave behind the current one fails")
    check.set_defaults(run=cmd_check)
    canary = sub.add_parser("canary", help="resolve the latest published family crates together")
    canary.add_argument("--waves")
    canary.add_argument("--wave")
    canary.add_argument("--patch", action="append", default=[], metavar="CRATE=PATH", help="resolve CRATE from a checkout, before publishing")
    canary.add_argument("--keep", metavar="DIR", help="write the scratch crate here instead of a temp directory")
    canary.set_defaults(run=cmd_canary)
    args = parser.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
