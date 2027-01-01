# SPDX-License-Identifier: AGPL-3.0-or-later
"""Offline Bengali voice typing powered by the bundled TinyASR Bengali model."""

from __future__ import annotations

import ctypes
import json
import os
import queue
import threading
import weakref
from pathlib import Path

from .paths import vendor_path

SAMPLE_RATE = 16000
LANGUAGE = "bn"
MODEL_FILE = "bn.tzf"
VAD_FILE = "silero_vad.onnx"
DLL_FILE = "tinyasr.dll"
API_VERSION = 10
CHUNK_SAMPLES = 5 * SAMPLE_RATE
MIN_RECORD_SECONDS = 0.35


class VoiceError(RuntimeError):
    """Voice typing could not start, capture audio, or run recognition."""


def _tinyasr_dir() -> Path:
    return vendor_path("tinyasr")


def voice_assets() -> tuple[Path, Path, Path]:
    """Return bundled (library, model, VAD) paths."""

    root = _tinyasr_dir()
    return root / DLL_FILE, root / "models" / MODEL_FILE, root / "models" / VAD_FILE


def join_pieces(pieces: list[list[dict]]) -> str:
    """Join TinyASR output pieces into one text string."""

    parts: list[str] = []
    line_break = ""
    for piece in pieces:
        for item in piece:
            text = str(item.get("text", ""))
            if not text.strip("\n"):
                line_break = text
                continue
            separator = line_break or ("" if item.get("join") else " ")
            parts.append(separator + text)
            line_break = ""
    return "".join(parts).strip()


class TinyASRRecognizer:
    """Small ctypes wrapper around the GPL/Apache TinyASR C API."""

    def __init__(
        self,
        model_path: Path | None = None,
        vad_path: Path | None = None,
        *,
        dll_path: Path | None = None,
        threads: int | None = None,
    ) -> None:
        default_dll, default_model, default_vad = voice_assets()
        dll_path = Path(dll_path) if dll_path is not None else default_dll
        model_path = Path(model_path) if model_path is not None else default_model
        vad_path = Path(vad_path) if vad_path is not None else default_vad
        for path in (dll_path, model_path, vad_path):
            if not path.is_file():
                raise VoiceError(f"Missing voice typing asset: {path.name}")
        try:
            self._lib = ctypes.CDLL(str(dll_path))
        except OSError as exc:
            raise VoiceError(f"Could not load TinyASR library: {exc}") from exc
        self._configure_api()
        if self._lib.tinyasr_version() != API_VERSION:
            raise VoiceError(
                f"TinyASR API version {self._lib.tinyasr_version()} is not supported"
            )
        error = ctypes.create_string_buffer(512)
        handle = self._lib.tinyasr_load_file(
            os.fsencode(model_path), os.fsencode(vad_path), error, len(error)
        )
        if not handle:
            message = error.value.decode("utf-8", errors="replace")
            raise VoiceError(f"Could not load Bengali voice model: {message}")
        self._handle = handle
        self._lock = threading.Lock()
        self._finalizer = weakref.finalize(self, self._lib.tinyasr_free, handle)
        self._lib.tinyasr_set_threads(handle, threads or min(4, os.cpu_count() or 2))

    def _configure_api(self) -> None:
        ptr, text, size = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t
        signatures = {
            "tinyasr_version": (ctypes.c_uint32, []),
            "tinyasr_load_file": (ptr, [text, text, text, size]),
            "tinyasr_set_threads": (None, [ptr, ctypes.c_uint32]),
            "tinyasr_free": (None, [ptr]),
            "tinyasr_file_new": (ptr, [ptr, text, ctypes.c_uint32, text, size]),
            "tinyasr_file_push": (None, [ptr, ptr, size]),
            "tinyasr_file_finish": (None, [ptr]),
            "tinyasr_file_next": (text, [ptr]),
            "tinyasr_file_free": (None, [ptr]),
        }
        for name, (result, arguments) in signatures.items():
            fn = getattr(self._lib, name)
            fn.restype = result
            fn.argtypes = arguments

    def close(self) -> None:
        finalizer = getattr(self, "_finalizer", None)
        if finalizer is not None and finalizer.alive:
            finalizer()
        self._handle = None

    def transcribe(self, audio, *, language: str = LANGUAGE, beam_size: int = 1) -> str:
        """Transcribe mono 16 kHz float32 audio to Unicode text."""

        import numpy as np

        samples = np.ascontiguousarray(audio, dtype=np.float32).reshape(-1)
        if samples.size == 0:
            return ""
        with self._lock:
            if self._handle is None:
                raise VoiceError("Voice model is closed")
            error = ctypes.create_string_buffer(512)
            file_handle = self._lib.tinyasr_file_new(
                self._handle, language.encode(), beam_size, error, len(error)
            )
            if not file_handle:
                message = error.value.decode("utf-8", errors="replace")
                raise VoiceError(f"Voice recognition failed: {message}")
            pieces: list[list[dict]] = []
            try:
                for start in range(0, samples.size, CHUNK_SAMPLES):
                    chunk = np.ascontiguousarray(
                        samples[start : start + CHUNK_SAMPLES], dtype=np.float32
                    )
                    self._lib.tinyasr_file_push(
                        file_handle, chunk.ctypes.data, chunk.size
                    )
                self._lib.tinyasr_file_finish(file_handle)
                while True:
                    raw = self._lib.tinyasr_file_next(file_handle)
                    if raw is None:
                        break
                    pieces.append(json.loads(raw))
            finally:
                self._lib.tinyasr_file_free(file_handle)
        return join_pieces(pieces)


def _resample(audio, source_rate: int):
    """Linearly resample mono float32 audio to 16 kHz."""

    import numpy as np

    if source_rate == SAMPLE_RATE or len(audio) < 2:
        return audio
    target_length = max(1, int(round(len(audio) * SAMPLE_RATE / source_rate)))
    old_x = np.linspace(0.0, 1.0, len(audio), endpoint=False)
    new_x = np.linspace(0.0, 1.0, target_length, endpoint=False)
    return np.interp(new_x, old_x, audio).astype(np.float32)


def _refresh_audio_devices(sd) -> None:
    """Reinitialize PortAudio so newly connected devices are visible.

    sounddevice initializes PortAudio when imported, and PortAudio caches the
    device list until it is reinitialized. Without this refresh, plugging in a
    microphone after the first voice attempt still reports device -1 until the
    app is restarted.
    """

    terminate = getattr(sd, "_terminate", None)
    initialize = getattr(sd, "_initialize", None)
    if callable(terminate):
        try:
            terminate()
        except Exception:
            pass
    if callable(initialize):
        try:
            initialize()
        except Exception:
            pass


def _input_device_info(sd) -> dict:
    """Return the default input device, falling back to the first input device."""

    try:
        info = sd.query_devices(kind="input")
        if info:
            return dict(info)
    except Exception:
        pass
    try:
        devices = sd.query_devices()
    except Exception as exc:
        raise VoiceError(
            "No microphone was found. Connect a microphone and try again."
        ) from exc
    if isinstance(devices, dict):
        devices = [devices]
    for index, info in enumerate(devices):
        try:
            if int(info.get("max_input_channels", 0)) > 0:
                result = dict(info)
                result.setdefault("index", index)
                return result
        except Exception:
            continue
    raise VoiceError("No microphone was found. Connect a microphone and try again.")


def _hostapi_rank(api: dict) -> int:
    name = str(api.get("name", "")).casefold()
    if "wasapi" in name:
        return 0
    if "directsound" in name:
        return 1
    if "mme" in name:
        return 2
    if "wdm" in name:
        return 3
    return 4


def _input_candidates(sd) -> list[dict]:
    """Return input devices in a resilient fallback order.

    WASAPI and DirectSound devices are preferred over MME defaults because
    MME can fail with host error -9999 when Windows blocks microphone access
    or the requested sample rate is unsupported.
    """

    candidates: list[dict] = []
    seen: set[object] = set()

    def add(info, index=None) -> None:
        if not isinstance(info, dict):
            return
        if "max_input_channels" in info:
            try:
                channels = int(info.get("max_input_channels") or 0)
            except Exception:
                channels = 0
            if channels <= 0:
                return
        device_index = info.get("index", index)
        key = (
            device_index
            if device_index is not None
            else (info.get("hostapi"), str(info.get("name", "")))
        )
        if key in seen:
            return
        seen.add(key)
        result = dict(info)
        if device_index is not None:
            result["index"] = device_index
        candidates.append(result)

    try:
        default = sd.query_devices(kind="input")
        if isinstance(default, dict):
            add(default, default.get("index"))
    except Exception:
        pass
    try:
        raw_devices = sd.query_devices()
        devices = [raw_devices] if isinstance(raw_devices, dict) else list(raw_devices or [])
    except Exception:
        devices = []
    try:
        hostapis = list(sd.query_hostapis() or [])
    except Exception:
        hostapis = []

    if devices and hostapis:
        for api in sorted(hostapis, key=_hostapi_rank):
            index = api.get("default_input_device", -1)
            if isinstance(index, int) and 0 <= index < len(devices):
                add(devices[index], index)
        ranked = []
        for index, info in enumerate(devices):
            if not isinstance(info, dict):
                continue
            api_index = info.get("hostapi", -1)
            api = hostapis[api_index] if isinstance(api_index, int) and 0 <= api_index < len(hostapis) else {}
            ranked.append((_hostapi_rank(api), index, info))
        for _rank, index, info in sorted(ranked, key=lambda item: (item[0], item[1])):
            add(info, index)
    else:
        for index, info in enumerate(devices):
            add(info, index)

    return candidates


def _candidate_rates(info: dict) -> list[int]:
    rates = [SAMPLE_RATE]
    try:
        default_rate = int(round(float(info.get("default_samplerate") or 0)))
    except Exception:
        default_rate = 0
    for rate in (default_rate, 48000, 44100):
        if rate > 0 and rate not in rates:
            rates.append(rate)
    return rates


def _microphone_privacy_blocked() -> bool:
    """Return True when Windows microphone privacy denies access."""

    try:
        import winreg
    except Exception:
        return False
    base = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"
    for path in (base, base + r"\NonPackaged"):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                value, _kind = winreg.QueryValueEx(key, "Value")
        except OSError:
            continue
        if str(value).strip().casefold() == "deny":
            return True
    return False


def _open_input_stream(sd, callback):
    """Refresh devices, choose an input, and open a mono float32 stream."""

    _refresh_audio_devices(sd)
    candidates = _input_candidates(sd)
    if not candidates:
        raise VoiceError("No microphone was found. Connect a microphone and try again.")

    for info in candidates[:12]:
        device = info.get("index")
        for rate in _candidate_rates(info):
            check_settings = getattr(sd, "check_input_settings", None)
            if callable(check_settings):
                try:
                    check_settings(
                        device=device,
                        channels=1,
                        dtype="float32",
                        samplerate=rate,
                    )
                except Exception:
                    continue
            kwargs = {
                "samplerate": rate,
                "channels": 1,
                "dtype": "float32",
                "callback": callback,
            }
            if device is not None:
                kwargs["device"] = device
            try:
                stream = sd.InputStream(**kwargs)
                try:
                    stream.start()
                except Exception:
                    try:
                        stream.close()
                    except Exception:
                        pass
                    raise
                return stream, rate
            except Exception:
                continue

    if _microphone_privacy_blocked():
        raise VoiceError(
            "Microphone access is blocked. Open Windows Settings > "
            "Privacy & security > Microphone and allow microphone access "
            "and desktop apps."
        )
    raise VoiceError(
        "Could not open the microphone. Check that a microphone is connected, "
        "not in use by another app, and allowed in Windows Settings > "
        "Privacy & security > Microphone."
    )


class VoiceTyper:
    """Record microphone audio and queue TinyASR Bengali text results.

    Events are tuples: ("state", "recording"|"transcribing"|"idle"),
    ("text", str), and ("error", str).
    """

    def __init__(self, events: queue.Queue | None = None, *, threads: int | None = None) -> None:
        self.events = events if events is not None else queue.Queue()
        self._threads = threads
        self._recognizer: TinyASRRecognizer | None = None
        self._stream = None
        self._stream_rate = SAMPLE_RATE
        self._frames: list = []
        self._frames_lock = threading.Lock()
        self._recording = False
        self._transcribing = False
        self._closed = False

    @property
    def is_recording(self) -> bool:
        return self._recording

    @property
    def is_transcribing(self) -> bool:
        return self._transcribing

    def start(self) -> bool:
        """Open the default microphone and begin recording."""

        if self._closed or self._recording or self._transcribing:
            return False
        try:
            import sounddevice as sd

            with self._frames_lock:
                self._frames = []

            def callback(indata, _frames, _time, _status) -> None:
                with self._frames_lock:
                    self._frames.append(indata.copy())

            stream, stream_rate = _open_input_stream(sd, callback)
            self._stream = stream
            self._stream_rate = stream_rate
            self._recording = True
            self.events.put(("state", "recording"))
            return True
        except VoiceError as exc:
            self._stream = None
            self._recording = False
            self.events.put(("error", str(exc)))
            self.events.put(("state", "idle"))
            return False
        except Exception as exc:
            self._stream = None
            self._recording = False
            self.events.put(("error", f"Could not start microphone: {exc}"))
            self.events.put(("state", "idle"))
            return False

    def stop(self) -> bool:
        """Stop recording and transcribe the captured audio in a worker thread."""

        if not self._recording:
            return False
        self._recording = False
        stream = self._stream
        self._stream = None
        try:
            if stream is not None:
                stream.stop()
                stream.close()
        except Exception:
            pass
        import numpy as np

        with self._frames_lock:
            frames = self._frames
            self._frames = []
        if not frames:
            self.events.put(("error", "No microphone audio was captured."))
            self.events.put(("state", "idle"))
            return False
        audio = np.concatenate([frame.reshape(-1) for frame in frames]).astype(
            np.float32, copy=False
        )
        audio = _resample(audio, self._stream_rate)
        if len(audio) < int(MIN_RECORD_SECONDS * SAMPLE_RATE):
            self.events.put(("error", "Recording is too short. Speak a little longer."))
            self.events.put(("state", "idle"))
            return False
        self._transcribing = True
        self.events.put(("state", "transcribing"))
        worker = threading.Thread(
            target=self._transcribe_worker, args=(audio,), daemon=True
        )
        self._worker = worker
        worker.start()
        return True

    def _transcribe_worker(self, audio) -> None:
        try:
            if self._recognizer is None:
                self._recognizer = TinyASRRecognizer(threads=self._threads)
            text = self._recognizer.transcribe(audio, language=LANGUAGE)
            if text.strip():
                self.events.put(("text", text.strip()))
            else:
                self.events.put(("error", "No Bengali speech was recognized."))
        except Exception as exc:
            self.events.put(("error", f"Voice typing failed: {exc}"))
        finally:
            self._join_worker()
            self._transcribing = False
            self.events.put(("state", "idle"))

    def _join_worker(self) -> None:
        worker = getattr(self, "_worker", None)
        if (
            worker is not None
            and worker.is_alive()
            and worker is not threading.current_thread()
        ):
            worker.join(timeout=1.0)

    def close(self) -> None:
        self._closed = True
        self._recording = False
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass
        if self._recognizer is not None:
            self._recognizer.close()
            self._recognizer = None


def voice_self_test() -> bool:
    """Verify the bundled voice model and native library can load and run."""

    try:
        import importlib

        import numpy as np

        importlib.import_module("sounddevice")
        recognizer = TinyASRRecognizer()
        try:
            silence = np.zeros(SAMPLE_RATE, dtype=np.float32)
            recognizer.transcribe(silence)
        finally:
            recognizer.close()
        return True
    except Exception:
        return False
