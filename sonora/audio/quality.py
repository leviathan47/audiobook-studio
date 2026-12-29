"""Measuring finished audio and checking it against audiobook requirements."""

import math
import re
from pathlib import Path

from . import ffmpeg

TARGETS = {
    # ACX asks for an RMS level between -23 and -18 dB with peaks under -3 dB.
    "audiobook": {"lufs": -20.0, "peak": -3.5},
    # Video sites play everything at about -14 LUFS; -16 leaves speech some headroom.
    "online": {"lufs": -16.0, "peak": -1.5},
}


def _number(pattern: str, text: str) -> float | None:
    found = re.findall(pattern, text)
    if not found:
        return None
    value = float(found[-1])
    return value if math.isfinite(value) else None


def measure(path: Path, cancel=None) -> dict:
    log = ffmpeg.run(["-i", path, "-af",
                      "silencedetect=noise=-50dB:d=6,astats=measure_perchannel=none,ebur128=peak=true:framelog=quiet",
                      "-f", "null", "-"], cancel=cancel)
    number = r"(-?(?:\d+(?:\.\d+)?|inf))"
    return {
        "lufs": _number(rf"I:\s+{number} LUFS", log),
        "peak": _number(rf"Peak:\s+{number} dBFS", log),
        "rms": _number(rf"RMS level dB: {number}", log),
        "noise_floor": _number(rf"Noise floor dB: {number}", log),
        "silences": len(re.findall(r"silence_end", log)),
    }


def loudness(path: Path, cancel=None) -> float | None:
    """Only the volume, in LUFS. Three times as fast as `measure`."""
    log = ffmpeg.run(["-i", path, "-af", "ebur128=framelog=quiet", "-f", "null", "-"], cancel=cancel)
    return _number(r"I:\s+(-?(?:\d+(?:\.\d+)?|inf)) LUFS", log)


def checks(levels: dict, loudness: str, characters: int, spoken_seconds: float) -> list[dict]:
    result = []

    def add(name: str, ok: bool, detail: str):
        result.append({"name": name, "ok": ok, "detail": detail})

    if levels["lufs"] is None:
        add("Sound", False, "The chapter is silent.")
        return result
    target = TARGETS[loudness]
    if loudness == "audiobook":
        rms = levels["rms"] if levels["rms"] is not None else -99
        add("Volume", -23 <= rms <= -18, f"Average {rms:.1f} dB. Audiobook stores ask for -23 to -18 dB.")
        add("Peaks", (levels["peak"] or -99) <= -3, f"Loudest moment {levels['peak']:.1f} dB. The limit is -3 dB.")
    else:
        add("Volume", abs(levels["lufs"] - target["lufs"]) <= 2,
            f"{levels['lufs']:.1f} LUFS. The target is {target['lufs']:.0f} LUFS.")
        add("Peaks", (levels["peak"] or -99) <= -1, f"Loudest moment {levels['peak']:.1f} dB. The limit is -1 dB.")
    floor = levels["noise_floor"]
    add("Background noise", floor is None or floor <= -60,
        "None." if floor is None else f"{floor:.0f} dB. The limit is -60 dB.")
    add("Long silences", levels["silences"] == 0,
        "None." if not levels["silences"] else f"{levels['silences']} longer than 6 seconds.")
    if characters > 200 and spoken_seconds > 0:
        pace = characters / spoken_seconds
        add("Reading pace", 6 <= pace <= 32, f"{pace:.0f} characters a second. Unusual values can mean missing words.")
    return result
