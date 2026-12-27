"""Join the native Cargo pin, selected source checkout and NCP 2 runtime.

These checks assume a trusted, stable local checkout and interpreter. They do not
attest the compiler, binary, filesystem or remote origin. No SDK is fetched here.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CRATE = ROOT / "src-tauri/crates/ncp-simulation"
REPO = "https://github.com/sepahead/NCP"
CORE = "sepahead-ncp-core"
RUST_VERSION = "2.0.0-rc.8"
PYTHON_VERSION = "2.0.0rc8"
SPEC_REVISION = 8
NEST_VERSIONS = ("3.10.0", "3.11.0")


def require(ok: bool, detail: str) -> None:
    if not ok:
        raise ValueError(detail)


def native_pin(crate: Path = CRATE) -> str:
    """Return the exact public revision selected by both Cargo files."""
    manifest = tomllib.loads((crate / "Cargo.toml").read_text())
    dep = manifest["dependencies"]["ncp"]
    rev = dep["rev"]
    require(re.fullmatch("[0-9a-f]{40}", rev) is not None, "expected a full NCP commit")
    require(dep == {"package": CORE, "git": REPO, "version": "=" + RUST_VERSION, "rev": rev}
            and "patch" not in manifest and "replace" not in manifest, "wrong NCP 2 dependency")
    packages = tomllib.loads((crate / "Cargo.lock").read_text())["package"]
    locked = [(p["version"], p.get("source")) for p in packages if p["name"] == CORE]
    require(locked == [(RUST_VERSION, f"git+{REPO}?rev={rev}#{rev}")], "NCP 2 lock differs from manifest")
    return rev


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(root), *args], text=True, timeout=10,
        env={"PATH": os.defpath, "GIT_NO_LAZY_FETCH": "1", "GIT_NO_REPLACE_OBJECTS": "1",
             "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0"},
    )


def check_files(root: Path, tree: str, expected: dict[str, str]) -> None:
    """Match the actual bytes, including unstaged changes and untracked importable files."""
    for name, oid in expected.items():
        path = root / name
        require(path.is_file() and path.resolve() == path, f"missing or redirected SDK source: {name}")
        raw = path.read_bytes()
        # Compare Git blob IDs, not mtimes or the index's assumption that a path is unchanged.
        actual = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw, usedforsecurity=False).hexdigest()
        require(actual == oid, f"modified SDK source: {name}")
    for path in (root / tree).rglob("*"):
        rel = path.relative_to(root)
        if "__pycache__" not in rel.parts:
            require(not path.is_symlink() and (path.is_dir() or rel.as_posix() in expected),
                    f"unexpected SDK source: {rel}")


def checkout(root: Path, rev: str, tree: str, manifest: str) -> dict:
    root = root.resolve(strict=True)
    require(git(root, "rev-parse", "--show-toplevel", "HEAD").splitlines() == [str(root), rev],
            "NCP checkout does not match the native commit")
    rules = "spec/ncp2-rules.json"
    listing = git(root, "ls-tree", "-r", "-z", rev, "--", tree, manifest, rules)
    expected = {}
    for record in listing.rstrip("\0").split("\0"):
        meta, name = record.split("\t", 1)
        mode, kind, oid = meta.split()
        require(mode in ("100644", "100755") and kind == "blob", f"not a source file: {name}")
        expected[name] = oid
    require(rules in expected and manifest in expected and any(p.startswith(tree + "/") for p in expected),
            "missing SDK roster")
    check_files(root, tree, expected)
    require(json.loads((root / rules).read_bytes())["revision"] == SPEC_REVISION, "wrong NCP specification revision")
    return tomllib.loads((root / manifest).read_text())


def load_sdk():
    """Load the selected Python sources before the controller can open a session."""
    require(not any(m == "ncp" or m.startswith("ncp.") for m in tuple(sys.modules)), "NCP was already loaded")
    selected = os.environ.get("CREBAIN_NCP_PYTHON")
    if not selected:  # Retain direct use with PYTHONPATH, but never trust it as evidence of a pin.
        spec = importlib.util.find_spec("ncp")
        if spec is None or spec.origin is None:
            raise ValueError("set CREBAIN_NCP_PYTHON to the pinned NCP checkout's python directory")
        selected = str(Path(spec.origin).parents[1])
    source = Path(selected).resolve(strict=True)
    require(source.name == "python", "expected the pinned NCP checkout's python directory")
    project = checkout(source.parent, native_pin(), "python/ncp", "python/pyproject.toml")["project"]
    require((project["name"], project["version"]) == ("sepahead-ncp", PYTHON_VERSION), "wrong Python SDK package")
    # -B prevents writes but still reads timestamp-based bytecode. Import from a fresh cache namespace.
    with tempfile.TemporaryDirectory() as cache:
        previous = sys.pycache_prefix
        sys.pycache_prefix = cache
        sys.path.insert(0, str(source))
        try:
            sdk = importlib.import_module("ncp")
        finally:
            sys.path.pop(0)
            sys.pycache_prefix = previous
    require(Path(sdk.__file__).resolve() == source / "ncp/__init__.py", "wrong loaded NCP path")
    require(sdk.PROTOCOL == 2 and sdk.IMPLEMENTATION == f"ncp-python/{PYTHON_VERSION}", "wrong Python NCP runtime")
    return sdk


def binaries(messages: list[dict], rev: str) -> Path:
    """Use the paths Cargo actually emitted, including with a custom target directory."""
    artifacts = [m for m in messages if m["reason"] == "compiler-artifact"]
    cores = [m for m in artifacts if m["target"]["name"] == "ncp"]
    require(len(cores) == 1 and cores[0]["package_id"] == f"git+{REPO}?rev={rev}#{CORE}@{RUST_VERSION}",
            "Cargo resolved a different NCP core")
    manifest = Path(cores[0]["manifest_path"]).resolve(strict=True)
    require(manifest.parts[-2:] == ("rust", "Cargo.toml"), "unexpected Rust SDK manifest")
    package = checkout(manifest.parents[1], rev, "rust/src", "rust/Cargo.toml")["package"]
    require((package["name"], package["version"]) == (CORE, RUST_VERSION), "wrong Rust SDK package")
    paths = [Path(m["executable"]).resolve(strict=True) for m in artifacts if m["executable"]
             and Path(m["manifest_path"]).resolve() == CRATE / "Cargo.toml"]
    require(sorted(p.name for p in paths) == ["crebain-ncp-controller", "crebain-ncp-loop", "crebain-ncp-simulation"]
            and len({p.parent for p in paths}) == 1, "missing or inconsistent native binaries")
    return paths[0].parent
