import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from agent import brief, store, tasks
from agent.tools import planner
from agent.tools.checker import check_plan

APP = Path(__file__).resolve().parents[1] / "app.py"
START = datetime(2026, 12, 2, 8)


def make_task(name="Read paper", **changes):
    return {"name": name, "kind": "study", "hours": 1, "deadline": START + timedelta(days=3),
            **changes}


class PlannerRegressionTests(unittest.TestCase):
    def setUp(self):
        self.cfg = {**store.profile()["planning"], "exercise_sessions_per_week": 0}

    def test_done_block_does_not_complete_a_second_task_with_the_same_name(self):
        todo = [make_task(id="paper-a"), make_task(id="paper-b")]
        prior = planner.plan_week(todo, [], self.cfg, start=START)
        done = prior["blocks"][0]
        result = planner.replan(todo, [], prior, [done["id"]], [], self.cfg, start=done["end"])
        self.assertEqual(result["done_hours"], {"paper-a": 1.0})
        self.assertEqual([block["task_id"] for block in result["blocks"]], ["paper-b"])
        check = check_plan(result["blocks"], [], todo, self.cfg, result["done_hours"])
        self.assertEqual(check["hard"], 0)

    def test_checker_counts_each_same_name_task_separately(self):
        todo = [make_task(id="paper-a"), make_task(id="paper-b")]
        plan = planner.plan_week(todo, [], self.cfg, start=START)
        check = check_plan(plan["blocks"][:1], [], todo, self.cfg)
        self.assertEqual(check["counts"], {"under_planned": 1})

    def test_legacy_saved_tasks_keep_ids_after_reordering_and_renaming(self):
        with TemporaryDirectory() as directory, patch.object(tasks, "FILE", Path(directory) / "tasks.json"):
            legacy = [make_task(deadline="2026-12-05 08:00") for _ in range(2)]
            tasks.FILE.write_text(json.dumps(legacy), encoding="utf-8")
            first, second = tasks.load()
            self.assertNotEqual(first["id"], second["id"])
            self.assertEqual(tasks.load(), [first, second])
            tasks.save([second, {**first, "name": "Edited name"}, make_task("New task")])
            saved = tasks.load()
            self.assertEqual([task["id"] for task in saved[:2]], [second["id"], first["id"]])
            self.assertEqual(len({task["id"] for task in saved}), 3)

    def test_name_only_baseline_still_matches_task(self):
        todo = [make_task(id="paper-a")]
        plan = planner.plan_week(todo, [], self.cfg, start=START)
        block = dict(plan["blocks"][0])
        block.pop("task_id")
        self.assertEqual(check_plan([block], [], todo, self.cfg)["hard"], 0)


class AppRegressionTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(patch.object(tasks, "FILE", Path(directory) / "tasks.json"))
        self.enterContext(patch.object(store, "now", return_value=START))

    def test_week_plan_ui_keeps_second_same_name_task_and_refresh_preserves_progress(self):
        tasks.save([make_task(), make_task()])
        app = AppTest.from_file(str(APP), default_timeout=15).run()
        original = app.session_state["plan"]
        study = [block for block in original["blocks"] if block["kind"] == "study"]
        selected = next(label for label in app.multiselect[0].options if label.startswith(
            study[0]["id"] + " ·"))
        app.multiselect[0].select(selected)
        next(button for button in app.button if button.label == "🔁 Re-plan").click().run()
        self.assertFalse(app.exception)
        done_hours = {study[0]["task_id"]: 1.0}
        self.assertEqual(app.session_state["plan"]["done_hours"], done_hours)
        self.assertEqual([block["task_id"] for block in app.session_state["plan"]["blocks"]
                          if block["kind"] == "study"], [study[1]["task_id"]])
        self.assertEqual(app.multiselect[0].value, [])
        next(button for button in app.button if "Refresh brief" in button.label).click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["plan"]["done_hours"], done_hours)

    def test_slow_live_refresh_keeps_demo_usable_and_loads_result(self):
        started = Event()
        release = Event()
        real_build = brief.build_brief

        def build(offline=False):
            if offline:
                return real_build(offline=True)
            started.set()
            if not release.wait(20):
                raise TimeoutError("Test did not release the simulated fetch")
            result = real_build(offline=True)
            result["news"]["source"] = "live-fixture"
            return result

        with patch.object(brief, "build_brief", side_effect=build):
            app = AppTest.from_file(str(APP), default_timeout=10).run()
            try:
                app.toggle(key="offline").set_value(False).run()
                self.assertTrue(started.wait(3))
                self.assertFalse(app.exception)
                self.assertEqual(len(app.tabs), 6)
                self.assertTrue(any("Fetching live sources" in info.value for info in app.info))
                self.assertEqual(app.session_state["brief"]["news"]["source"], "sample")
                future = app.session_state["live_brief_future"]
            finally:
                release.set()

            future.result(timeout=10)
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state["brief"]["news"]["source"], "live-fixture")
            app.toggle(key="offline").set_value(True).run()
            self.assertEqual(app.session_state["brief"]["news"]["source"], "sample")


if __name__ == "__main__":
    unittest.main()
