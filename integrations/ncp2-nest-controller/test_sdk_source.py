"""Offline NCP 2 selection controls. No NEST installation or external checkout."""

import hashlib
import json
import os
import py_compile
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check  # noqa: E402
import sdk_source as sdk  # noqa: E402


class SourceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.rev = sdk.native_pin()
        self.entry = self.root / "python/ncp/__init__.py"
        self.entry.parent.mkdir(parents=True)
        self.entry.write_text(f'PROTOCOL = 2\nIMPLEMENTATION = "ncp-python/{sdk.PYTHON_VERSION}"\n')
        self.project = self.root / "python/pyproject.toml"
        self.project.write_text(f'[project]\nname="sepahead-ncp"\nversion="{sdk.PYTHON_VERSION}"\n')
        self.rules = self.root / "spec/ncp2-rules.json"
        self.rules.parent.mkdir()
        self.rules.write_text(json.dumps({"revision": sdk.SPEC_REVISION}))
        self.enterContext(patch.dict(os.environ, CREBAIN_NCP_PYTHON=str(self.root / "python")))
        self.enterContext(patch.dict(sys.modules))
        self.git = self.enterContext(patch.object(sdk, "git", side_effect=self.read_git))
        self.snapshot()

    def snapshot(self):
        # Only the read-only Git commands are simulated. Use real bytes and the actual import path.
        self.listing = ""
        for path in (self.entry, self.project, self.rules):
            data = path.read_bytes()
            oid = hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()
            self.listing += f"100644 blob {oid}\t{path.relative_to(self.root)}\0"

    def read_git(self, root, command, *args):
        self.assertEqual(root, self.root)
        if command == "rev-parse":
            return f"{root}\n{self.rev}\n"
        self.assertEqual(command, "ls-tree")
        self.assertEqual(args[2], self.rev)
        return self.listing

    def test_native_manifest_lock_and_sdk_release_agree(self):
        # A version update must not leave the Python package or spec revision behind.
        self.assertEqual(sdk.RUST_VERSION, f"2.0.0-rc.{sdk.SPEC_REVISION}")
        self.assertEqual(sdk.PYTHON_VERSION, f"2.0.0rc{sdk.SPEC_REVISION}")
        for name in ("Cargo.toml", "Cargo.lock"):
            shutil.copy(sdk.CRATE / name, self.root / name)
        self.assertEqual(sdk.native_pin(self.root), self.rev)
        lock = self.root / "Cargo.lock"
        lock.write_text(lock.read_text().replace(self.rev, "0" * 40))
        with self.assertRaisesRegex(ValueError, "lock differs"):
            sdk.native_pin(self.root)

    def test_exact_package_load_ignores_old_bytecode(self):
        good = self.entry.read_bytes()
        self.entry.write_bytes(good.replace(b"PROTOCOL = 2", b"PROTOCOL = 1"))
        stamp = self.entry.stat().st_mtime_ns
        py_compile.compile(str(self.entry), doraise=True)
        self.entry.write_bytes(good)
        os.utime(self.entry, ns=(stamp, stamp))
        loaded = sdk.load_sdk()
        self.assertEqual(loaded.PROTOCOL, 2)
        self.assertEqual(Path(loaded.__file__), self.entry)
        with self.assertRaisesRegex(ValueError, "already loaded"):
            sdk.load_sdk()

    def test_wrong_revision_refused_before_import(self):
        self.rev = "0" * 40
        with self.assertRaisesRegex(ValueError, "native commit"):
            sdk.load_sdk()
        self.assertNotIn("ncp", sys.modules)

    def test_changed_and_extra_files_are_not_a_clean_checkout(self):
        extra = self.entry.parent / "unexpected.py"
        extra.write_text("# untracked")
        with self.assertRaisesRegex(ValueError, "unexpected SDK source"):
            sdk.load_sdk()
        extra.unlink()
        self.entry.write_text("# changed")
        with self.assertRaisesRegex(ValueError, "modified SDK source"):
            sdk.load_sdk()
        self.assertNotIn("ncp", sys.modules)

    def test_wrong_spec_package_and_runtime(self):
        for path, old, new, message in (
            (self.rules, str(sdk.SPEC_REVISION), "0", "specification"),
            (self.project, sdk.PYTHON_VERSION, "1.0.0", "package"),
            (self.entry, sdk.PYTHON_VERSION, "1.0.0", "runtime"),
        ):
            with self.subTest(path=path):
                text = path.read_text()
                path.write_text(text.replace(old, new))
                self.snapshot()
                with self.assertRaisesRegex(ValueError, message):
                    sdk.load_sdk()
                path.write_text(text)

    def test_openings_and_coverage_require_the_selected_implementations(self):
        config = check.configs(self.root, "python")["one-network-one-drone"]
        summary = {"steps": check.STEPS, "controllers": [{"nest": "3.10.0"}], "worlds": config["worlds"]}
        report = {"steps": check.STEPS, "controllers": 1, "worlds": 1, "proposals": check.STEPS}
        rust, python = f"ncp-rust/{sdk.RUST_VERSION}", f"ncp-python/{sdk.PYTHON_VERSION}"
        implementations = {"world": rust, "controller": python}

        def contract(raw):
            value = json.loads(raw)
            return SimpleNamespace(application=value["application"], version=value["version"],
                                   identity=hashlib.sha256(raw).hexdigest())

        def iterate(path):
            role = path.name.split("-")[0]
            application = "body" if role == "world" else "controller"
            identity = contract((sdk.CRATE / "contracts" / f"crebain.{application}.v1.json").read_bytes()).identity
            request = {"op": "open", "body": {"contract": identity}}
            reply = {"request": "open-id", "outcome": "ok",
                     "body": {"contract": identity, "implementation": implementations[role]}}
            frames = (SimpleNamespace(frame=SimpleNamespace(message=m, identity="open-id")) for m in (request, reply))
            return SimpleNamespace(header={"implementation": rust}), frames

        fake = SimpleNamespace(IMPLEMENTATION=python, Contract=SimpleNamespace(from_bytes=contract),
                               transcript=SimpleNamespace(iterate=iterate), HANDSHAKE_BOUND=65536,
                               decode=lambda frame, bound: frame)
        with patch.dict(sys.modules, nest_controller=SimpleNamespace(ncp=fake)):
            check.check_runtime(config, self.root, summary, report)
            for role in implementations:
                with patch.dict(implementations, {role: "older"}), self.assertRaisesRegex(ValueError, "opening"):
                    check.check_runtime(config, self.root, summary, report)
            for field, value in (("worlds", True), ("proposals", 0)):
                with self.assertRaisesRegex(ValueError, "verifier counts"):
                    check.check_runtime(config, self.root, summary, {**report, field: value})
            with self.assertRaisesRegex(ValueError, "PyNEST"):
                check.check_runtime(config, self.root, {**summary, "controllers": [{"nest": "unknown"}]}, report)

    def test_unexpected_cargo_resolution_or_missing_binary(self):
        core = {"reason": "compiler-artifact", "package_id": "path+file:///not-the-pinned-source",
                "target": {"name": "ncp"}, "executable": None}
        with self.assertRaisesRegex(ValueError, "different NCP core"):
            sdk.binaries([core], self.rev)
        core["package_id"] = f"git+{sdk.REPO}?rev={self.rev}#{sdk.CORE}@{sdk.RUST_VERSION}"
        manifest = self.root / "rust/Cargo.toml"
        manifest.parent.mkdir()
        manifest.touch()
        core["manifest_path"] = str(manifest)
        artifacts = [core]
        for name in ("crebain-ncp-loop", "crebain-ncp-controller", "crebain-ncp-simulation"):
            path = self.root / name
            path.touch()
            artifacts.append({"reason": "compiler-artifact", "manifest_path": str(sdk.CRATE / "Cargo.toml"),
                              "target": {"name": name}, "executable": str(path)})
        package = {"package": {"name": sdk.CORE, "version": sdk.RUST_VERSION}}
        with patch.object(sdk, "checkout", return_value=package):
            self.assertEqual(sdk.binaries(artifacts, self.rev), self.root)
            with self.assertRaisesRegex(ValueError, "inconsistent native binaries"):
                sdk.binaries(artifacts[:-1], self.rev)


if __name__ == "__main__":
    unittest.main()
