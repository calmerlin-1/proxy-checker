"""Headless TUI smoke tests."""

from __future__ import annotations

import asyncio
import unittest

from textual.widgets import Select

from modules.plugins import bootstrap
from modules.tui import HeapApp


class TuiTests(unittest.TestCase):
    def test_plan_tab_and_load_best(self) -> None:
        async def scenario() -> None:
            registry, loaded = bootstrap()
            app = HeapApp(registry=registry, loaded=loaded)
            async with app.run_test(size=(150, 45)) as pilot:
                await pilot.pause()
                self.assertEqual(app.query_one("#tabs").active, "tab-plan")
                self.assertGreaterEqual(len(app.plan_entries), 1)
                self.assertGreaterEqual(
                    app.query_one("#plan-table").row_count, 1
                )

                app.query_one("#plan-intent", Select).value = "download"
                app.run_plan()
                await pilot.pause()
                self.assertEqual(
                    app.plan_entries[0].spec.slug, "download/curl"
                )

                await app.load_best_plan()
                await pilot.pause()
                self.assertEqual(app.current.slug, "download/curl")
                self.assertEqual(app.query_one("#tabs").active, "tab-configure")

                await app.session.execute("profile")
                await app.session.execute("plan")
                await pilot.pause()
                self.assertEqual(app.query_one("#tabs").active, "tab-plan")
                app.exit()

        asyncio.run(scenario())

    def test_compose_tab_renders_python(self) -> None:
        async def scenario() -> None:
            registry, loaded = bootstrap()
            app = HeapApp(registry=registry, loaded=loaded)
            async with app.run_test(size=(150, 45)) as pilot:
                await pilot.pause()
                app.query_one("#compose-execution", Select).value = "inmem"
                app.query_one("#compose-encryption", Select).value = "stream-hmac"
                app.query_one("#compose-transport", Select).value = "ssl-socket"
                app.query_one("#compose-packaging", Select).value = "zip"
                await pilot.pause()
                self.assertTrue(app.render_compose(notify=False))
                self.assertIn("def execute", app.compose_text)
                self.assertIn("ssl.create_default_context", app.compose_text)
                compile(app.compose_text, "<compose>", "exec")
                app.exit()

        asyncio.run(scenario())

    def test_console_set_and_preview(self) -> None:
        async def scenario() -> None:
            registry, loaded = bootstrap()
            app = HeapApp(registry=registry, loaded=loaded)
            async with app.run_test(size=(150, 45)) as pilot:
                await pilot.pause()
                await app.session.execute("use revshell/bash")
                await app.session.execute("set LHOST 10.10.14.7")
                await app.session.execute("set LPORT 9001")
                await pilot.pause()
                self.assertEqual(app.get_option("LHOST"), "10.10.14.7")
                self.assertEqual(app.get_option("LPORT"), "9001")
                preview = app.query_one("#preview").text
                self.assertIn("10.10.14.7", preview)
                self.assertIn("9001", preview)
                app.exit()

        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
