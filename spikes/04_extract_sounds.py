"""Phase 0 item 4: can Skyrim's sound archives be extracted and decoded to WAV?

Throwaway. Reads the archives without changing them. It surveys every file's format, then
decodes 20 files of each type and saves the first as a WAV in OUT_DIR, which must be outside
the repository.

Usage: python 04_extract_sounds.py SKYRIM_DATA_DIR OUT_DIR   (needs: pip install av numpy)
"""

import io
import struct
import sys
import wave
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

import av
import numpy as np

ARCHIVES = ("Skyrim - Sounds.bsa", "Skyrim - Voices_en0.bsa")
SIZE_MASK = 0x3FFFFFFF  # the top two bits of a file's size field are flags
COMPRESSION_TOGGLE = 0x40000000
SAMPLES = 20


def entries(f: BinaryIO) -> Iterator[tuple[str, int, int]]:
    """Yield (path, offset, size) for every file in a version 105 archive.

    Layout: header, folder records, then for each folder its name and file records, then all
    file names in the same order, then the file data.
    """
    magic, version, folders_at, flags, folders, _, _, names_size, _ = struct.unpack(
        "<4s8I", f.read(36)
    )
    if magic != b"BSA\0" or version != 105:
        raise SystemExit(f"Not a Skyrim Special Edition archive: {magic!r}, version {version}")
    if flags & 0x100:
        raise SystemExit("File names are embedded in the data, which this check does not handle")
    f.seek(folders_at)
    # A folder record is: name hash, file count, padding, offset. Only the count is needed.
    counts = [struct.unpack("<QIIQ", f.read(24))[1] for _ in range(folders)]
    records = []
    for count in counts:
        name_length = f.read(1)[0]
        folder = f.read(name_length)[:-1].decode("cp1252")  # drop the closing zero byte
        for _ in range(count):
            _, size, offset = struct.unpack("<QII", f.read(16))
            # The archive sets a default; a file's own flag reverses it.
            if bool(flags & 4) != bool(size & COMPRESSION_TOGGLE):
                raise SystemExit("Found a compressed file, which this check does not handle")
            records.append((folder, offset, size & SIZE_MASK))
    names = f.read(names_size).split(b"\0")
    for (folder, offset, size), name in zip(records, names, strict=False):
        yield f"{folder}\\{name.decode('cp1252')}", offset, size


def unwrap_fuz(data: bytes) -> bytes:
    """A .fuz file is lip-sync data followed by xWMA audio. Return only the audio."""
    magic, _, lip_size = struct.unpack("<4sII", data[:12])
    if magic != b"FUZE":
        raise ValueError(f"not a .fuz file: {magic!r}")
    return data[12 + lip_size :]


def describe(head: bytes) -> str:
    """Name the audio format from the first bytes of a RIFF file (WAV or xWMA)."""
    if head[:4] != b"RIFF":
        return f"unknown header {head[:4]!r}"
    at = head.find(b"fmt ")
    if at < 0:
        return "RIFF, format not in the first bytes"
    tag, channels, rate, _, _, bits = struct.unpack("<HHIIHH", head[at + 8 : at + 24])
    codec = {1: f"PCM {bits}-bit", 0x161: "WMA v2"}.get(tag, f"format tag {tag:#x}")
    return f"{head[8:12].decode()} {codec}, {channels} ch, {rate} Hz"


def decode(data: bytes) -> tuple[np.ndarray, int]:
    """Decode any supported audio to 16-bit samples, shaped (time, channels), and its rate."""
    with av.open(io.BytesIO(data)) as container:
        stream = container.streams.audio[0]
        codec = stream.codec_context
        resampler = av.AudioResampler(format="s16", layout=codec.layout, rate=codec.rate)
        frames = [r for frame in container.decode(stream) for r in resampler.resample(frame)]
        frames += resampler.resample(None)  # flush what the resampler still holds
        samples = np.concatenate([frame.to_ndarray().ravel() for frame in frames])
        return samples.reshape(-1, codec.channels), codec.rate


def matches_original(data: bytes, samples: np.ndarray) -> bool:
    """A WAV file is already samples, so decoding must return exactly the bytes in it."""
    with wave.open(io.BytesIO(data)) as original:
        return original.readframes(original.getnframes()) == samples.tobytes()


def save(samples: np.ndarray, rate: int, path: Path) -> None:
    with wave.open(str(path), "wb") as out:
        out.setnchannels(samples.shape[1])
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples.tobytes())


def main() -> None:
    data_dir, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    out_dir.mkdir(parents=True, exist_ok=True)
    for archive in ARCHIVES:
        with (data_dir / archive).open("rb") as f:
            files = list(entries(f))
            formats: Counter[str] = Counter()
            by_kind: dict[str, list[tuple[str, int, int]]] = {}
            for path, offset, size in files:
                kind = path.rsplit(".", 1)[-1]
                by_kind.setdefault(kind, []).append((path, offset, size))
                f.seek(offset)
                head = f.read(min(size, 256))
                if kind == "fuz":  # skip the lip-sync data to reach the audio header
                    f.seek(offset + 12 + struct.unpack("<I", head[8:12])[0])
                    head = f.read(256)
                formats[f".{kind}: {describe(head)}"] += 1
            print(f"\n{archive}: {len(files)} files")
            for name, count in formats.most_common():
                print(f"  {count:6}  {name}")
            for kind, members in by_kind.items():
                chosen = members[:: max(1, len(members) // SAMPLES)][:SAMPLES]  # spread evenly
                seconds, silent, exact = 0.0, 0, 0
                for i, (_, offset, size) in enumerate(chosen):
                    f.seek(offset)
                    data = f.read(size)
                    samples, rate = decode(unwrap_fuz(data) if kind == "fuz" else data)
                    seconds += len(samples) / rate
                    silent += not samples.any()
                    exact += kind == "wav" and matches_original(data, samples)
                    if i == 0:
                        save(samples, rate, out_dir / f"sample_{kind}.wav")
                print(f"  decoded {len(chosen)} .{kind}: {seconds:.0f} s of audio, {silent} silent")
                if kind == "wav":
                    print(f"    identical to the archived samples: {exact} of {len(chosen)}")


if __name__ == "__main__":
    main()
