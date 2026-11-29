"""Pump acknowledgements and offline entry points with injected transports."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src/python"))
import hold_test
import logger
import pick_cycles
import pick_in_place


class PumpTests(unittest.TestCase):
    def test_rejected_or_failed_off_remains_unconfirmed(self):
        transport = Mock()
        for failure in ("network", "rejected", "invalid"):
            with self.subTest(failure=failure):
                transport.reset_mock(side_effect=True)
                response = transport.post.return_value
                response.status_code = 200
                response.json.return_value = {"ok": False} if failure == "rejected" else {"ok": "true"}
                if failure == "network":
                    transport.post.side_effect = requests.ConnectionError
                pump = logger.Mg400Pump("http://test.invalid", False, transport=transport)
                pump.set_mode("off")
                self.assertFalse(pump.flush(1))
                pump.set_mode("suck")
                self.assertFalse(pump.flush(1))
                self.assertEqual(transport.post.call_count, 1)

    def test_failed_start_requests_off_once_and_blocks_restart(self):
        transport = Mock()
        ack = Mock(status_code=200)
        ack.json.return_value = {"ok": True}
        transport.post.side_effect = [requests.ConnectionError, ack]
        pump = logger.Mg400Pump("http://test.invalid", False, transport=transport)
        pump.set_mode("suck")
        self.assertFalse(pump.flush(1, expected_mode="suck"))
        self.assertTrue(pump.flush(1, expected_mode="off"))
        pump.set_mode("blow")
        self.assertTrue(pump.flush(1, expected_mode="off"))
        self.assertEqual([c.kwargs["json"]["mode"] for c in transport.post.call_args_list],
                         ["suck", "off"])

    def test_watchdog_latches_off_after_telemetry_returns(self):
        transport = Mock()
        transport.post.return_value.status_code = 200
        transport.post.return_value.json.return_value = {"ok": True}
        pump = logger.Mg400Pump("http://test.invalid", False, transport=transport)
        pump.set_mode("suck")
        self.assertTrue(pump.flush(1))
        watchdog = logger.Watchdog(pump)
        watchdog._last -= 1
        watchdog._stop = Mock()
        watchdog._stop.wait.side_effect = (False, True)
        watchdog.run()
        self.assertTrue(pump.flush(1))
        watchdog.feed()
        pump.set_mode("suck")
        self.assertTrue(watchdog.tripped)
        self.assertTrue(pump.flush(1))
        self.assertEqual([c.kwargs["json"]["mode"] for c in transport.post.call_args_list],
                         ["suck", "off"])

    def test_dry_run_replays_local_telemetry_without_device_or_output(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "telemetry.jsonl"
            source.write_bytes(b'{"t":10,"adc":123,"p":-0.5,"pump":0}\nnot JSON\n')
            argv = ["logger", "--dry-run", "--replay", str(source)]
            with (patch.object(sys, "argv", argv), patch.object(logger, "open_atom") as usb,
                  patch("requests.sessions.Session.request") as network, patch("builtins.print") as output):
                logger.main()
                output.assert_called_once_with("Dry-run: 1 valid telemetry rows; no output file created.")
                usb.assert_not_called()
                network.assert_not_called()
            self.assertEqual(list(Path(folder).iterdir()), [source])

    def test_capture_only_records_rows_and_never_writes_to_serial(self):
        with TemporaryDirectory() as folder:
            output = Path(folder) / "capture.csv"
            connection = Mock()
            connection.readline.side_effect = (b'{"letter":"A"}\n', b'bad\n',
                                                b'{"t":10,"adc":123,"p":-0.5,"pump":1}\n', KeyboardInterrupt)
            argv = ["logger", "--capture-only", "--port", "COM5", "--csv-out", str(output)]
            with (patch.object(sys, "argv", argv), patch.object(logger, "open_atom") as usb,
                  patch.object(logger, "send_command") as command, patch.object(logger, "Mg400Pump") as pump,
                  patch("requests.sessions.Session.request") as network):
                usb.return_value.__enter__.return_value = connection
                logger.main()
                usb.assert_called_once_with("COM5", 115200)
                with self.assertRaises(SystemExit):
                    logger.main()  # existing evidence cannot be overwritten
                usb.assert_called_once()
                command.assert_not_called()
                pump.assert_not_called()
                network.assert_not_called()
                connection.write.assert_not_called()
            self.assertEqual(output.read_text().splitlines(), ["t_ms,adc,p_kpa,pump", "10,123,-0.5,1"])

    def test_capture_only_refuses_serial_urls_and_commands(self):
        for options in (["--port", "socket://example.invalid:10"], ["--port", "COM5", "--zero"],
                        ["--port", "COM5", "--station", "http://example.invalid"],
                        ["--port", "COM5", "--mode", "suction"]):
            with (patch.object(sys, "argv", ["logger", "--capture-only", *options]),
                  patch.object(logger, "open_atom") as usb, self.assertRaises(SystemExit)):
                logger.main()
                usb.assert_not_called()

    def test_cli_dry_run_and_blocked_live_paths_open_nothing(self):
        common = ["--port", "invalid", "--on-kpa", "-40", "--off-kpa", "-75", "--min-off-ms", "100"]
        ports = ["--port", "invalid", "--csv-out", "/no/log"]
        for module, extra in ((logger, common), (pick_cycles, ports),
                              (hold_test, ports), (pick_in_place, ports)):
            with (patch.object(module, "open_atom") as usb,
                  patch("requests.sessions.Session.request") as network):
                with patch.object(sys, "argv", ["tool", *extra, "--dry-run"]):
                    module.main()
                with patch.object(sys, "argv", ["tool", *extra]):
                    with self.assertRaises(SystemExit):
                        module.main()
                usb.assert_not_called()
                network.assert_not_called()


if __name__ == "__main__":
    unittest.main()
