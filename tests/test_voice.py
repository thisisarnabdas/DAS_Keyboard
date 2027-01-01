# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests for offline Bengali voice typing."""

from __future__ import annotations

import queue
import sys
import threading
import types
import unittest
from unittest import mock

from das_keyboard.voice import (
    TinyASRRecognizer,
    VoiceTyper,
    join_pieces,
    voice_assets,
)


class FakeRecognizer:
    def __init__(self, text: str = "আমি বাংলায় গান গাই", gate=None) -> None:
        self.text = text
        self.gate = gate
        self.calls: list[tuple[int, str, str]] = []
        self.closed = False

    def transcribe(self, audio, *, language: str = "bn", beam_size: int = 1) -> str:
        self.calls.append((len(audio), str(audio.dtype), language))
        if self.gate is not None:
            self.gate.wait(timeout=2.0)
        return self.text

    def close(self) -> None:
        self.closed = True


def make_fake_sounddevice(chunks: int = 40, supported_rate: int | None = None):
    import numpy as np

    instances = []

    class FakeStream:
        def __init__(self, *, samplerate, channels, dtype, callback, device=None):
            if supported_rate is not None and samplerate != supported_rate:
                raise RuntimeError("Invalid sample rate")
            self.samplerate = samplerate
            self.device = device
            self.callback = callback
            self.started = False
            self.stopped = False
            self.closed = False
            instances.append(self)

        def start(self) -> None:
            self.started = True
            frame = np.full((160, 1), 0.01, dtype=np.float32)
            for _ in range(chunks):
                self.callback(frame, 160, None, None)

        def stop(self) -> None:
            self.stopped = True

        def close(self) -> None:
            self.closed = True

    module = types.ModuleType("sounddevice")
    module.InputStream = FakeStream
    module.query_devices = lambda kind=None: {
        "index": 0,
        "default_samplerate": 48000,
    }
    return module, instances


class VoiceLogicTests(unittest.TestCase):
    def test_join_pieces_handles_spaces_joins_and_line_breaks(self):
        pieces = [
            [
                {"text": "আমি"},
                {"text": "বাংলা", "join": False},
            ],
            [
                {"text": "\n"},
                {"text": "গান"},
                {"text": "গাই", "join": True},
            ],
        ]
        self.assertEqual(join_pieces(pieces), "আমি বাংলা\nগানগাই")
        self.assertEqual(join_pieces([]), "")

    def test_voice_typer_records_stops_and_emits_text(self):
        fake_sd, streams = make_fake_sounddevice(chunks=40)
        events: queue.Queue = queue.Queue()
        typer = VoiceTyper(events=events)
        gate = threading.Event()
        fake_recognizer = FakeRecognizer(gate=gate)
        typer._recognizer = fake_recognizer
        with mock.patch.dict(sys.modules, {"sounddevice": fake_sd}):
            self.assertTrue(typer.start())
            self.assertTrue(typer.is_recording)
            self.assertEqual(events.get_nowait(), ("state", "recording"))
            self.assertTrue(typer.stop())
            self.assertFalse(typer.is_recording)
            self.assertTrue(typer.is_transcribing)
            gate.set()
            typer._worker.join(timeout=5)
        collected = []
        while not events.empty():
            collected.append(events.get_nowait())
        self.assertEqual(collected[0], ("state", "transcribing"))
        self.assertIn(("text", "আমি বাংলায় গান গাই"), collected)
        self.assertEqual(collected[-1], ("state", "idle"))
        self.assertEqual(fake_recognizer.calls[0], (6400, "float32", "bn"))
        self.assertTrue(streams[0].started)
        self.assertTrue(streams[0].stopped)
        self.assertTrue(streams[0].closed)

    def test_voice_typer_rejects_short_recording(self):
        fake_sd, _streams = make_fake_sounddevice(chunks=2)
        events: queue.Queue = queue.Queue()
        typer = VoiceTyper(events=events)
        with mock.patch.dict(sys.modules, {"sounddevice": fake_sd}):
            self.assertTrue(typer.start())
            events.get_nowait()
            self.assertFalse(typer.stop())
        self.assertEqual(events.get_nowait()[0], "error")
        self.assertEqual(events.get_nowait(), ("state", "idle"))
        self.assertFalse(typer.is_transcribing)

    def test_voice_typer_refreshes_devices_after_microphone_is_connected(self):
        fake_sd, streams = make_fake_sounddevice(chunks=40)
        state = {"plugged": False, "refreshed": 0}

        def terminate() -> None:
            state["refreshed"] += 1

        def initialize() -> None:
            pass

        def query_devices(kind=None):
            if not state["plugged"]:
                raise RuntimeError("Error querying device -1")
            info = {
                "name": "USB Microphone",
                "index": 7,
                "max_input_channels": 1,
                "default_samplerate": 48000.0,
            }
            if kind == "input":
                return info
            return [
                {"name": "Speakers", "max_input_channels": 0},
                info,
            ]

        fake_sd._terminate = terminate
        fake_sd._initialize = initialize
        fake_sd.query_devices = query_devices
        events: queue.Queue = queue.Queue()
        typer = VoiceTyper(events=events)
        with mock.patch.dict(sys.modules, {"sounddevice": fake_sd}):
            self.assertFalse(typer.start())
            self.assertEqual(
                events.get_nowait(),
                (
                    "error",
                    "No microphone was found. Connect a microphone and try again.",
                ),
            )
            self.assertEqual(events.get_nowait(), ("state", "idle"))
            self.assertEqual(state["refreshed"], 1)

            state["plugged"] = True
            self.assertTrue(typer.start())
            self.assertEqual(events.get_nowait(), ("state", "recording"))
            self.assertEqual(state["refreshed"], 2)
            self.assertEqual(streams[0].device, 7)
            typer.close()

    def test_voice_typer_falls_back_to_first_input_and_device_sample_rate(self):
        fake_sd, streams = make_fake_sounddevice(chunks=40, supported_rate=44100)
        info = {
            "name": "USB Microphone",
            "index": 3,
            "max_input_channels": 1,
            "default_samplerate": 44100.0,
        }

        def query_devices(kind=None):
            if kind == "input":
                raise RuntimeError("Error querying device -1")
            return [{"name": "Speakers", "max_input_channels": 0}, info]

        fake_sd.query_devices = query_devices
        events: queue.Queue = queue.Queue()
        typer = VoiceTyper(events=events)
        with mock.patch.dict(sys.modules, {"sounddevice": fake_sd}):
            self.assertTrue(typer.start())
            self.assertEqual(events.get_nowait(), ("state", "recording"))
            self.assertEqual(len(streams), 1)
            self.assertEqual(streams[0].device, 3)
            self.assertEqual(streams[0].samplerate, 44100)
            self.assertEqual(typer._stream_rate, 44100)
            typer.close()

    def test_voice_typer_falls_back_to_wasapi_when_mme_fails(self):
        fake_sd, streams = make_fake_sounddevice(chunks=40)
        mme = {
            "index": 0,
            "hostapi": 0,
            "name": "Headset (MME)",
            "max_input_channels": 1,
            "default_samplerate": 44100.0,
        }
        wasapi = {
            "index": 1,
            "hostapi": 1,
            "name": "Headset (WASAPI)",
            "max_input_channels": 1,
            "default_samplerate": 48000.0,
        }

        def query_devices(kind=None):
            if kind == "input":
                return dict(mme)
            return [mme, wasapi]

        original_stream = fake_sd.InputStream

        class FailingMME:
            def __new__(cls, **kwargs):
                if kwargs.get("device") == 0:
                    raise RuntimeError(
                        "Error opening InputStream: Unanticipated host error "
                        "[PaErrorCode -9999]: 'Undefined external error.' [MME error 1]"
                    )
                return original_stream(**kwargs)

        fake_sd.InputStream = FailingMME
        fake_sd.query_devices = query_devices
        fake_sd.query_hostapis = lambda: [
            {"name": "MME", "default_input_device": 0},
            {"name": "Windows WASAPI", "default_input_device": 1},
        ]
        events: queue.Queue = queue.Queue()
        typer = VoiceTyper(events=events)
        with mock.patch.dict(sys.modules, {"sounddevice": fake_sd}):
            self.assertTrue(typer.start())
            self.assertEqual(events.get_nowait(), ("state", "recording"))
            self.assertEqual(streams[0].device, 1)
            self.assertEqual(streams[0].samplerate, 16000)
            typer.close()

    def test_voice_typer_reports_microphone_privacy_error(self):
        fake_sd, _streams = make_fake_sounddevice(chunks=40)
        info = {"index": 0, "default_samplerate": 48000.0}
        fake_sd.query_devices = lambda kind=None: info if kind == "input" else [info]

        def fail(**kwargs):
            raise RuntimeError(
                "Error opening InputStream: Unanticipated host error "
                "[PaErrorCode -9999]: 'Undefined external error.' [MME error 1]"
            )

        fake_sd.InputStream = fail
        events: queue.Queue = queue.Queue()
        typer = VoiceTyper(events=events)
        with mock.patch.dict(sys.modules, {"sounddevice": fake_sd}), mock.patch(
            "das_keyboard.voice._microphone_privacy_blocked", return_value=True
        ):
            self.assertFalse(typer.start())
        kind, message = events.get_nowait()
        self.assertEqual(kind, "error")
        self.assertIn("Microphone access is blocked", message)
        self.assertIn("Windows Settings", message)
        self.assertEqual(events.get_nowait(), ("state", "idle"))

    def test_bundled_tinyasr_assets_load_and_transcribe_silence(self):
        import numpy as np

        for path in voice_assets():
            self.assertTrue(path.is_file(), path)
        recognizer = TinyASRRecognizer()
        try:
            self.assertEqual(
                recognizer.transcribe(np.zeros(16000, dtype=np.float32)), ""
            )
        finally:
            recognizer.close()
        with self.assertRaises(Exception):
            recognizer.transcribe(np.zeros(16000, dtype=np.float32))


if __name__ == "__main__":
    unittest.main()
