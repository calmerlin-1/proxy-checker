"""Core tests: registry, rendering, planner, composer, output, plugins."""

from __future__ import annotations

import base64
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import heaphasteus
from modules import builder, capabilities, composer, output, planner
from modules.errors import HeapError
from modules.plugins import bootstrap


def _fill_required(spec) -> dict[str, str]:
    values = spec.defaults()
    for option in spec.options:
        if option.required and not values.get(option.name):
            if option.kind == "host":
                values[option.name] = "10.0.0.5"
            elif option.kind == "port":
                values[option.name] = "4444"
            elif option.kind == "url":
                values[option.name] = "https://10.0.0.5:8443/payload.bin"
            else:
                values[option.name] = "test"
    return values


class RegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, cls.loaded = bootstrap()

    def test_catalog_loaded(self) -> None:
        self.assertGreaterEqual(len(self.registry.specs), 22)
        self.assertEqual(len(self.loaded.errors), 0)

    def test_every_payload_renders(self) -> None:
        for spec in self.registry.all():
            with self.subTest(slug=spec.slug):
                result = builder.build(
                    spec, _fill_required(spec), registry=self.registry
                )
                self.assertTrue(result.text.strip())
                self.assertEqual(len(result.sha256), 64)
                self.assertIn(spec.slug.replace("/", "_"), result.filename)

    def test_encoding_and_wrapper_are_exclusive(self) -> None:
        spec = self.registry.get("revshell/python")
        with self.assertRaises(HeapError):
            builder.build(
                spec,
                spec.defaults(),
                encoding="base64",
                wrapper="b64-exec",
                registry=self.registry,
            )

    def test_python_payloads_compile(self) -> None:
        for spec in self.registry.all():
            if spec.language != "python":
                continue
            with self.subTest(slug=spec.slug):
                result = builder.build(
                    spec, _fill_required(spec), registry=self.registry
                )
                compile(result.text, f"<{spec.slug}>", "exec")

    def test_base64_round_trip(self) -> None:
        spec = self.registry.get("revshell/python")
        result = builder.build(
            spec,
            spec.defaults(),
            encoding="base64",
            registry=self.registry,
        )
        decoded = base64.b64decode(result.text).decode("utf-8")
        self.assertIn("socket", decoded)

    def test_secure_download_defaults(self) -> None:
        for slug in ("download/curl", "download/wget"):
            spec = self.registry.get(slug)
            self.assertEqual(spec.transport, "https")
            self.assertTrue(spec.defaults()["URL"].startswith("https://"))

    def test_tls_variants_present(self) -> None:
        for slug in (
            "revshell/python-tls",
            "revshell/bash-tls",
            "revshell/powershell-tls",
        ):
            spec = self.registry.get(slug)
            self.assertEqual(spec.transport, "tls")
            self.assertTrue(spec.interactive)


class PlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry, _loaded = bootstrap()

    def test_secure_only_excludes_tcp(self) -> None:
        profile = planner.TargetProfile()
        entries = planner.plan(self.registry, profile)
        slugs = [entry.spec.slug for entry in entries]
        self.assertIn("revshell/python-tls", slugs)
        self.assertNotIn("revshell/bash", slugs)
        self.assertNotIn("revshell/python", slugs)

    def test_lab_mode_allows_tcp(self) -> None:
        profile = planner.TargetProfile(secure_only=False)
        slugs = [entry.spec.slug for entry in planner.plan(self.registry, profile)]
        self.assertIn("revshell/bash", slugs)
        self.assertIn("revshell/python", slugs)

    def test_windows_profile(self) -> None:
        profile = planner.TargetProfile(
            os="windows",
            intent="any",
            interpreters=frozenset({"powershell"}),
            utilities=frozenset({"certutil", "reg"}),
        )
        entries = planner.plan(self.registry, profile)
        slugs = [entry.spec.slug for entry in entries]
        self.assertIn("revshell/powershell-tls", slugs)
        self.assertIn("download/powershell", slugs)
        self.assertFalse(any(slug.endswith("/bash") for slug in slugs))

    def test_download_intent(self) -> None:
        profile = planner.TargetProfile(intent="download")
        entries = planner.plan(self.registry, profile)
        self.assertTrue(entries)
        self.assertTrue(all(e.spec.category == "download" for e in entries))
        self.assertEqual(entries[0].spec.transport, "https")

    def test_auto_fill(self) -> None:
        profile = planner.TargetProfile(lhost="10.10.14.7", lport=9001)
        spec = self.registry.get("revshell/python-tls")
        values = planner.auto_fill(spec, profile)
        self.assertEqual(values["LHOST"], "10.10.14.7")
        self.assertEqual(values["LPORT"], "9001")
        self.assertEqual(values["VERIFY"], "true")

    def test_auto_fill_lab_disables_verification(self) -> None:
        profile = planner.TargetProfile(
            lhost="10.10.14.7", lport=9001, secure_only=False
        )
        python_tls = self.registry.get("revshell/python-tls")
        bash_tls = self.registry.get("revshell/bash-tls")
        self.assertEqual(
            planner.auto_fill(python_tls, profile)["VERIFY"], "false"
        )
        self.assertEqual(
            planner.auto_fill(bash_tls, profile)["S_CLIENT_OPTS"], ""
        )

    def test_empty_profile_can_have_no_matches(self) -> None:
        profile = planner.TargetProfile(
            os="windows",
            intent="revshell",
            interpreters=frozenset(),
            utilities=frozenset(),
            egress=frozenset({"https", "tls"}),
        )
        self.assertEqual(planner.plan(self.registry, profile), [])

    def test_invalid_profile(self) -> None:
        with self.assertRaises(HeapError):
            planner.TargetProfile(lport=70000)
        with self.assertRaises(HeapError):
            planner.TargetProfile(intent="nonsense")


class ComposerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        bootstrap()

    def test_python_recipes_compile(self) -> None:
        recipes = [
            composer.Recipe(
                execution="subprocess",
                transport="ssl-socket",
                packaging="zip",
                encryption="stream-hmac",
                payload="id",
                host="127.0.0.1",
                port=4444,
                key="k" * 32,
            ),
            composer.Recipe(
                execution="inmem",
                packaging="serialize",
                encryption="hmac",
                key="k" * 32,
            ),
            composer.Recipe(
                execution="os-exec",
                transport="socket",
                packaging="tar",
            ),
        ]
        for recipe in recipes:
            with self.subTest(recipe=composer.summary(recipe)):
                code = composer.render(recipe)
                compile(code, "<recipe>", "exec")

    def test_empty_recipe_rejected(self) -> None:
        with self.assertRaises(HeapError):
            composer.render(composer.Recipe(execution=None))

    def test_bash_pack_from_plugin(self) -> None:
        languages = capabilities.pack_languages()
        self.assertIn("python", languages)
        self.assertIn("bash", languages)
        pack = capabilities.get_pack("bash")
        self.assertTrue(pack.by_category("execution"))


class OutputTests(unittest.TestCase):
    def test_save_and_history(self) -> None:
        registry, _loaded = bootstrap()
        spec = registry.get("revshell/python-tls")
        result = builder.build(spec, spec.defaults(), registry=registry)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = output.save(result, root=root)
            self.assertTrue(path.exists())
            self.assertEqual(path.read_text(), result.text)
            history = output.load_history(root=root)
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0]["slug"], spec.slug)

    def test_composer_save(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = output.save_generated(
                "print('hello')\n",
                language="python",
                recipe="execution=inmem",
                root=root,
            )
            self.assertTrue(path.exists())
            self.assertIn("compose_python", path.name)
            self.assertEqual(len(output.load_history(root=root)), 1)


class CliTests(unittest.TestCase):
    def test_recipe_no_save(self) -> None:
        recipe = json.dumps(
            {
                "execution": "inmem",
                "packaging": "zip",
                "payload": "print(1)",
            }
        )
        out = io.StringIO()
        with redirect_stdout(out):
            code = heaphasteus.main(["--recipe", recipe, "--no-save"])
        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertIn("def execute", text)
        compile(text, "<recipe>", "exec")

    def test_recipe_unknown_field(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            code = heaphasteus.main(
                ["--recipe", '{"bogus": 1}', "--no-save"]
            )
        self.assertEqual(code, 2)
        self.assertIn("unknown recipe field", err.getvalue())


if __name__ == "__main__":
    unittest.main()
