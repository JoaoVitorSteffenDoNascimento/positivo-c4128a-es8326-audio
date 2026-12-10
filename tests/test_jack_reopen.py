# SPDX-License-Identifier: BSD-3-Clause
import json
import unittest

import vision14_jack_reopen as jr


class JackReopenTests(unittest.TestCase):
    def test_parse_sink_port_found_missing_and_invalid(self):
        payload = json.dumps([
            {"name": "other", "active_port": "hdmi-output-0", "state": "SUSPENDED"},
            {"name": jr.SINK, "active_port": "vision14-headphones", "state": "RUNNING"},
        ])
        self.assertEqual(jr.parse_sink_port(payload), ("vision14-headphones", "RUNNING"))
        self.assertEqual(jr.parse_sink_port("[]"), (None, None))
        self.assertEqual(jr.parse_sink_port("not-json"), (None, None))

    def test_reopen_sink_runs_suspend_and_resume_in_order(self):
        events = []

        def fake_run(cmd, **_kwargs):
            events.append(("run", cmd))

        def fake_sleep(seconds):
            events.append(("sleep", seconds))

        jr.reopen_sink(run_fn=fake_run, sleep_fn=fake_sleep)
        self.assertEqual(
            events,
            [
                ("run", ["pactl", "suspend-sink", jr.SINK, "1"]),
                ("sleep", 0.15),
                ("run", ["pactl", "suspend-sink", jr.SINK, "0"]),
            ],
        )

    def test_reopen_sink_always_resumes_on_error(self):
        calls = []

        def fake_run(cmd, **_kwargs):
            calls.append(cmd)
            if cmd[-1] == "1":
                raise RuntimeError("boom")

        with self.assertRaises(RuntimeError):
            jr.reopen_sink(run_fn=fake_run, sleep_fn=lambda _s: None)
        self.assertEqual(
            calls,
            [
                ["pactl", "suspend-sink", jr.SINK, "1"],
                ["pactl", "suspend-sink", jr.SINK, "0"],
            ],
        )


if __name__ == "__main__":
    unittest.main()
