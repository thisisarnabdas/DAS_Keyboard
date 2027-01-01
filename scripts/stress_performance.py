#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Rapid stress and performance checks for DAS Keyboard and its converter.

Run from the repository root with the project virtual environment:

    .venv\\Scripts\\python.exe scripts\\stress_performance.py
    .venv\\Scripts\\python.exe scripts\\stress_performance.py --corpus path\\to\\files

The script uses only Python and the standard library.  It measures CPU and
wall time without tracemalloc active, then takes separate bounded
tracemalloc samples for Python heap peaks so timing stays representative.
"""

from __future__ import annotations

import argparse
import ctypes
import gc
import json
import os
import platform
import sys
import time
import tracemalloc
from ctypes import wintypes
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VK_SPACE = 0x20
for entry in (str(ROOT), str(ROOT / "vendor" / "ansi2unicode")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from ansi2unicode import convert_file, convert_text  # noqa: E402
from das_keyboard.converter_logic import to_unicode  # noqa: E402
from das_keyboard.engine import TypingEngine  # noqa: E402
from das_keyboard.global_hook import (  # noqa: E402
    GlobalDASKEYHook,
    VK_BACK,
    VK_RETURN,
    Action,
)
from das_keyboard.layout import (  # noqa: E402
    load_classic_layout,
    load_unicode_layout,
)


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


_KERNEL32 = ctypes.WinDLL("kernel32") if sys.platform == "win32" else None
_PSAPI = ctypes.WinDLL("psapi") if sys.platform == "win32" else None
if _KERNEL32 is not None and _PSAPI is not None:
    _KERNEL32.GetCurrentProcess.restype = wintypes.HANDLE
    _PSAPI.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_ProcessMemoryCounters),
        wintypes.DWORD,
    ]
    _PSAPI.GetProcessMemoryInfo.restype = wintypes.BOOL


def rss_mib() -> float | None:
    if _KERNEL32 is None or _PSAPI is None:
        return None
    counters = _ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    if not _PSAPI.GetProcessMemoryInfo(
        _KERNEL32.GetCurrentProcess(), ctypes.byref(counters), counters.cb
    ):
        return None
    return counters.WorkingSetSize / (1024 * 1024)


def measure(label: str, func, *, repeats: int = 1, results: list) -> object:
    gc.collect()
    before = rss_mib()
    cpu0 = time.process_time()
    wall0 = time.perf_counter()
    value = None
    for _ in range(repeats):
        value = func()
    cpu = time.process_time() - cpu0
    wall = time.perf_counter() - wall0
    after = rss_mib()
    entry = {
        "name": label,
        "cpu_s": round(cpu, 4),
        "wall_s": round(wall, 4),
        "repeats": repeats,
    }
    if before is not None and after is not None:
        entry["rss_delta_mib"] = round(after - before, 2)
    results.append(entry)
    print(
        f"{label}: wall={wall:.4f}s cpu={cpu:.4f}s"
        + (f" rss_delta={after - before:+.2f}MiB" if before is not None else "")
    )
    return value


def measure_peak(label: str, func, *, results: list) -> tuple[object, float]:
    gc.collect()
    tracemalloc.start()
    try:
        value = func()
        current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    peak_mib = peak / (1024 * 1024)
    current_mib = current / (1024 * 1024)
    results.append(
        {
            "name": label,
            "peak_py_mib": round(peak_mib, 3),
            "current_py_mib": round(current_mib, 3),
        }
    )
    print(
        f"{label}: py_peak={peak_mib:.3f}MiB py_final={current_mib:.3f}MiB"
    )
    return value, peak_mib


def engine_stress(keys: int, results: list) -> dict:
    unicode_layout = load_unicode_layout()
    classic_layout = load_classic_layout()

    unicode_keys = [(vk, False) for vk in sorted(unicode_layout.keys)]
    unicode_keys += [
        (VK_SPACE, False),
        (188, False),
        (190, False),
        (VK_BACK, False),
        (VK_RETURN, False),
    ]
    classic_keys = [(vk, False) for vk in sorted(classic_layout.keys)]
    classic_keys += [(VK_SPACE, False), (VK_BACK, False), (VK_RETURN, False)]

    def run(layout, key_list, count):
        engine = TypingEngine(layout)
        feed = engine.feed
        n = len(key_list)
        action_count = 0
        for index in range(count):
            vk, shift = key_list[index % n]
            result = feed(vk, shift=shift)
            action_count += len(result.actions)
        return engine, action_count

    engine, actions = measure(
        f"engine_unicode_{keys // 1000}k",
        lambda: run(unicode_layout, unicode_keys, keys),
        results=results,
    )
    summary = {
        "unicode_actions": actions,
        "unicode_text_length": len(engine.text),
        "unicode_cursor": engine.cursor,
    }
    classic_engine, classic_actions = measure(
        f"engine_classic_{keys // 1000}k",
        lambda: run(classic_layout, classic_keys, keys),
        results=results,
    )
    summary["classic_actions"] = classic_actions
    summary["classic_text_length"] = len(classic_engine.text)

    sample_keys = min(keys, 15000)
    _, peak = measure_peak(
        f"engine_memory_{sample_keys // 1000}k",
        lambda: run(unicode_layout, unicode_keys, sample_keys)[0].text,
        results=results,
    )
    summary["engine_peak_py_mib"] = round(peak, 3)

    sample_actions = []
    for index in range(5000):
        if index % 5 == 0:
            sample_actions.append(Action("backspace", count=1))
        else:
            sample_actions.append(Action("text", text="কো"))

    def append_events():
        events = []
        append = GlobalDASKEYHook._append_action_events
        for action in sample_actions:
            append(events, action)
        return events

    events = measure(
        "action_batch_5000",
        append_events,
        results=results,
    )
    summary["input_events"] = len(events)
    return summary


def converter_stress(scale: float, results: list) -> dict:
    sentence = "Avwg evsjvq Mvb MvB, evsjv Avgvi fvlv|"
    expected = "আমি বাংলায় গান গাই, বাংলা আমার ভাষা।"
    assert convert_text(sentence) == expected
    large_text = (sentence + " ") * max(100, int(6000 * scale))
    small_text = sentence * 8
    small_repeats = max(50, int(1500 * scale))

    converted = measure(
        "convert_text_large",
        lambda: convert_text(large_text),
        results=results,
    )
    assert converted and expected in converted
    summary = {"large_chars": len(large_text), "large_output_chars": len(converted)}

    small_result = measure(
        "convert_text_rapid_small",
        lambda: [convert_text(small_text + str(i % 10)) for i in range(small_repeats)],
        results=results,
    )
    summary["small_calls"] = len(small_result)

    measure(
        "to_unicode_rapid_small",
        lambda: [to_unicode(small_text + str(i % 10)) for i in range(small_repeats)],
        results=results,
    )

    _, peak = measure_peak(
        "convert_text_large_memory",
        lambda: convert_text(large_text),
        results=results,
    )
    summary["converter_peak_py_mib"] = round(peak, 3)
    return summary


def corpus_stress(corpus: Path, output_root: Path, results: list) -> dict:
    sources = sorted(
        path
        for path in corpus.rglob("*")
        if path.is_file()
        and path.suffix.lower() in (".docx", ".pdf")
        and not path.name.startswith("~$")
    )
    if not sources:
        raise SystemExit(f"No .docx or .pdf files found under {corpus}")
    gc.collect()
    before = rss_mib()
    cpu0 = time.process_time()
    wall0 = time.perf_counter()
    errors = 0
    timings = []
    docx_count = 0
    pdf_count = 0
    for source in sources:
        relative = source.relative_to(corpus)
        target_dir = output_root / relative.parent
        start = time.perf_counter()
        try:
            written = convert_file(source, target_dir)
            for path in written.values():
                if not Path(path).is_file() or Path(path).stat().st_size == 0:
                    errors += 1
            if source.suffix.lower() == ".docx":
                docx_count += 1
            else:
                pdf_count += 1
        except Exception as exc:  # keep stress run going, report at end
            errors += 1
            print(f"ERROR {relative}: {type(exc).__name__}: {exc}")
        timings.append((time.perf_counter() - start, str(relative)))
    cpu = time.process_time() - cpu0
    wall = time.perf_counter() - wall0
    after = rss_mib()
    entry = {
        "name": f"corpus_{len(sources)}_files",
        "cpu_s": round(cpu, 4),
        "wall_s": round(wall, 4),
        "files": len(sources),
        "docx": docx_count,
        "pdf": pdf_count,
        "errors": errors,
        "files_per_s": round(len(sources) / wall, 2) if wall else None,
    }
    if before is not None and after is not None:
        entry["rss_after_mib"] = round(after, 2)
        entry["rss_delta_mib"] = round(after - before, 2)
    results.append(entry)
    print(
        f"corpus: files={len(sources)} (docx={docx_count}, pdf={pdf_count}) "
        f"errors={errors} wall={wall:.3f}s cpu={cpu:.3f}s "
        f"rate={len(sources) / wall:.2f} files/s"
    )
    timings.sort(reverse=True)
    print("slowest:")
    for seconds, relative in timings[:5]:
        print(f"  {seconds * 1000:.1f}ms {relative}")
    return {"corpus": entry, "slowest": timings[:5]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keys", type=int, default=80000, help="quick typing key count")
    parser.add_argument("--scale", type=float, default=1.0, help="text workload multiplier")
    parser.add_argument("--corpus", type=Path, help="folder of .docx/.pdf files to convert")
    parser.add_argument(
        "--corpus-output",
        type=Path,
        default=None,
        help="output folder for --corpus (default: temporary folder under the temp dir)",
    )
    parser.add_argument("--json", action="store_true", help="print JSON summary only at end")
    args = parser.parse_args()

    results: list[dict] = []
    summary: dict = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "results": results,
    }
    if not args.json:
        print(f"Python {platform.python_version()} on {platform.platform()}")
        print(f"Starting RSS: {rss_mib():.2f}MiB" if rss_mib() is not None else "")
    summary["engine"] = engine_stress(max(1000, args.keys), results)
    summary["converter"] = converter_stress(max(0.1, args.scale), results)
    if args.corpus is not None:
        corpus = args.corpus.resolve()
        if args.corpus_output is not None:
            output = args.corpus_output.resolve()
        else:
            output = Path(os.environ.get("TEMP", str(ROOT))) / "das_stress_output"
        summary["corpus_result"] = corpus_stress(corpus, output, results)
        if summary["corpus_result"]["corpus"]["errors"]:
            summary["ok"] = False
        else:
            summary["ok"] = True
    else:
        summary["ok"] = True
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print("ok" if summary["ok"] else "FAILED")
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
