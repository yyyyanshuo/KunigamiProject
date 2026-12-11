"""Trim an isolated Eleven v3 MP3 tail while preserving the original audio frames."""

import subprocess

import numpy as np


def _tail_cut_seconds(pcm: bytes) -> float | None:
    # 320 mono samples at 16 kHz are 20 ms. Ignore an incomplete final frame.
    samples = np.frombuffer(pcm, dtype="<f4")
    frames = samples[:samples.size // 320 * 320].reshape(-1, 320)
    quiet = np.einsum("ij,ij->i", frames, frames) < 320 * 1e-5  # RMS below -50 dBFS
    edges = np.flatnonzero(np.diff(quiet, prepend=False, append=False)).reshape(-1, 2)
    for start, end in reversed(edges):
        if len(quiet) - end > 10:  # Speech resumed for more than 200 ms.
            break
        if start > 0 and end - start >= 40:  # At least 800 ms of quiet after speech.
            return (start + 12) * 0.02  # Keep 240 ms for a natural release.
    return None


def _ffmpeg(audio: bytes, *output_args: str) -> bytes:
    return subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-f", "mp3", "-i", "pipe:0",
         "-map", "0:a:0", *output_args, "pipe:1"],
        input=audio, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=3,
    ).stdout


def trim_v3_tail(audio: bytes) -> bytes:
    try:
        # Bound decode memory and bypass longer clips instead of evaluating a partial ending.
        pcm = _ffmpeg(audio, "-t", "120", "-ar", "16000", "-ac", "1", "-f", "f32le")
        if len(pcm) >= 120 * 16000 * 4:
            return audio
        cut = _tail_cut_seconds(pcm)
        if cut is not None:
            return _ffmpeg(audio, "-t", f"{cut:.3f}", "-c:a", "copy", "-f", "mp3") or audio
    except (OSError, subprocess.SubprocessError):
        pass  # Audio playback remains available when FFmpeg is absent or fails.
    return audio
