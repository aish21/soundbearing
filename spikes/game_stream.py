"""Phase 1: three ways to hear one program alone, and how far each runs behind the whole PC.

Throwaway. One helper program plays faint noise as "the game", another plays different noise as
"everything else". Noise never repeats, so matching a recording against the original shows
exactly which sample was heard, and so where each stream is, to the sample.

Usage: python game_stream.py          (faint hiss, about 1 min: five starts, every way at once)
       python game_stream.py alone    (faint hiss, about 40 s: each way alone, with its CPU time)
       python game_stream.py life     (faint hiss, about 20 s: a game that starts late and exits)
       python game_stream.py stall    (faint hiss, about 15 s: each listener is held up once)
       python game_stream.py holds    (faint hiss, about 15 s: where a hold-up lands, and how long)
       python game_stream.py surround (faint hiss, about 30 s: needs Windows Sonic switched on)
"""

import collections
import ctypes
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pyaudiowpatch as pa
from scipy.signal import correlate

sys.coinit_flags = 0  # comtypes reads this on import: Windows answers on another thread
sys.path.insert(0, str(Path(__file__).parent / "skyrim_session"))
import capture_system_or_process_audio as cspa  # noqa: E402
import comtypes  # noqa: E402
import process_loopback as windows  # noqa: E402
import proctap  # noqa: E402
from pycaw.api.audioclient import IAudioClient  # noqa: E402
from pycaw.pycaw import AudioUtilities  # noqa: E402

from soundbearing.capture import Capture, WholePcSource  # noqa: E402
from soundbearing.game_source import GameSource  # noqa: E402
from soundbearing.ring_buffer import RingBuffer  # noqa: E402

RATE, BLOCK = 48_000, 480
VOLUME = 0.003  # about -50 dB: audible as a faint hiss
CHECK = 4_800  # look for lost samples every 100 ms
LOOPBACK, EVENTS = 0x20000, 0x40000  # what to ask Windows for
FLAGS = {1: "sound was lost", 2: "silent", 4: "bad timestamp"}
HOLD = 1.5  # longer than any of the three keeps sound waiting


@dataclass
class Heard:
    """What one way of listening delivered, in the order it arrived."""

    arrivals: list[float] = field(default_factory=list)
    sound: list[bytes] = field(default_factory=list)
    stamps: list[tuple[int, int, int]] = field(default_factory=list)  # Windows: flags, place, time
    notes: list[str] = field(default_factory=list)
    hold_at: float = float("inf")  # when to hold the listener up, once, for HOLD seconds

    def take(self, data: bytes, arrived: float) -> None:
        self.arrivals.append(arrived)
        self.sound.append(data)
        if arrived >= self.hold_at:
            self.hold_at = float("inf")
            time.sleep(HOLD)


Way = Callable[[int, float, Heard], None]


def noise(seed: int, seconds: float) -> np.ndarray:
    """Different noise in each ear, so swapped or mixed channels would show."""
    shape = (int(seconds * RATE), 2)
    return (np.random.default_rng(seed).standard_normal(shape) * VOLUME).astype(np.float32)


def play(seed: int, seconds: float, log: Path, wait: float, linger: float) -> None:
    """Runs in its own process. Logs when each block was handed to Windows."""
    sound, times = noise(seed, seconds), []

    def callback(_in, frames, _time, _status):
        start = len(times) * BLOCK
        times.append(time.perf_counter())  # the same clock in every process on Windows
        block = sound[start : start + frames]
        return block.tobytes(), pa.paContinue if len(block) == frames else pa.paComplete

    time.sleep(wait)  # a game that has started but has made no sound yet
    audio = pa.PyAudio()
    device = audio.get_host_api_info_by_type(pa.paWASAPI)["defaultOutputDevice"]
    stream = audio.open(RATE, 2, pa.paFloat32, output=True, output_device_index=device,
                        frames_per_buffer=BLOCK, stream_callback=callback)  # fmt: skip
    while stream.is_active():
        time.sleep(0.05)
    np.save(log, times)
    stream.close()
    audio.terminate()
    time.sleep(linger)  # a game that is still open but has gone quiet


def until_then(until: float) -> None:
    time.sleep(max(0, until - time.perf_counter()))


def whole_pc(_pid: int, until: float, heard: Heard) -> None:
    with WholePcSource(heard.take):
        until_then(until)


def game_only(pid: int, until: float, heard: Heard) -> None:
    with GameSource(pid, heard.take):
        until_then(until)


def with_proctap(pid: int, until: float, heard: Heard) -> None:
    with proctap.ProcessAudioCapture(pid, on_data=lambda d, _n: heard.take(d, time.perf_counter())):
        until_then(until)


def with_cspa(pid: int, until: float, heard: Heard) -> None:
    with cspa.capture(cspa.process(pid, scope="tree")) as stream:
        expected = None
        while time.perf_counter() < until:
            outcome = stream.read(frames=BLOCK, timeout_ms=100)
            now = time.perf_counter()
            for block in outcome.blocks:
                heard.take(block.to_bytes(), now)
                shape = (block.rate, block.channels, block.sample_format.value)
                if shape != (RATE, 2, "f32") and not heard.notes:
                    heard.notes.append(f"unexpected format {shape}")
                if expected not in (None, block.sequence):
                    heard.notes.append(f"block number jumped {expected} -> {block.sequence}")
                expected = block.sequence + 1
            if outcome.reason.value not in ("complete", "timeout"):
                kind = outcome.boundary_kind.value if outcome.boundary_kind else ""
                heard.notes.append(f"{outcome.reason.value} {kind}".strip())
                if outcome.reason.value in ("eof", "failure"):
                    return


def program_client(pid: int):
    """Ask Windows for the sound of one program and the programs it started."""
    target = windows.Target(1, pid, 0)
    variant = windows.Variant(65, (0, 0, 0), ctypes.sizeof(target), ctypes.addressof(target))
    answer, operation = windows.Answer(), ctypes.POINTER(windows.Operation)()
    activate = ctypes.windll.mmdevapi.ActivateAudioInterfaceAsync
    activate.restype = comtypes.HRESULT
    activate(ctypes.c_wchar_p(r"VAD\Process_Loopback"), ctypes.byref(IAudioClient._iid_),
             ctypes.byref(variant), answer.QueryInterface(windows.Handler),
             ctypes.byref(operation))  # fmt: skip
    if not answer.ready.wait(5):
        raise OSError("Windows did not answer")
    result, interface = comtypes.HRESULT(), ctypes.POINTER(comtypes.IUnknown)()
    operation.GetActivateResult(ctypes.byref(result), ctypes.byref(interface))
    return interface.QueryInterface(IAudioClient)


def pc_client(_pid: int):
    client = AudioUtilities.GetSpeakers()._dev.Activate(IAudioClient._iid_, 23, None)
    return client.QueryInterface(IAudioClient)


def with_windows(make_client: Callable, events: bool = True, buffer_s: float = 0.2,
                 holds: tuple[tuple[float, float], ...] = (), inside: bool = False) -> Way:
    """Ask Windows directly, keeping what it says about each packet.

    `holds` are (seconds into the run, seconds to hold the reader up). With `inside` they land
    while a packet is still checked out from Windows; otherwise between packets.
    """

    def capture(pid: int, until: float, heard: Heard) -> None:
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        client = make_client(pid)
        client.Initialize(0, LOOPBACK | (EVENTS if events else 0), int(buffer_s * 1e7), 0,
                          windows.sound_format(2), None)  # fmt: skip
        ready = ctypes.windll.kernel32.CreateEventW(None, False, False, None)
        if events:
            client.SetEventHandle(ready)
        source = client.GetService(windows.CaptureClient._iid_)
        source = source.QueryInterface(windows.CaptureClient)
        data, frames, flags = ctypes.c_void_p(), ctypes.c_uint32(), ctypes.c_uint32()
        waiting, place, moment = ctypes.c_uint32(), ctypes.c_uint64(), ctypes.c_uint64()
        client.Start()
        began, todo = time.perf_counter(), list(holds)
        while time.perf_counter() < until:
            if events:
                ctypes.windll.kernel32.WaitForSingleObject(ready, 100)
            else:
                time.sleep(0.002)
            while True:
                source.GetNextPacketSize(ctypes.byref(waiting))
                if not waiting.value:
                    break
                source.GetBuffer(ctypes.byref(data), ctypes.byref(frames), ctypes.byref(flags),
                                 ctypes.byref(place), ctypes.byref(moment))  # fmt: skip
                size = frames.value * 8
                quiet = flags.value & 2  # Windows says: treat this packet as silence
                sound = bytes(size) if quiet else ctypes.string_at(data.value, size)
                arrived = time.perf_counter()
                if inside and todo and arrived - began >= todo[0][0]:
                    time.sleep(todo.pop(0)[1])
                source.ReleaseBuffer(frames.value)  # hand the packet back before anything else
                heard.stamps.append((flags.value, place.value, moment.value))
                heard.take(sound, arrived)
            if not inside and todo and time.perf_counter() - began >= todo[0][0]:
                time.sleep(todo.pop(0)[1])
        client.Stop()

    return capture


PROGRAM_WAYS: dict[str, Way] = {
    "proc-tap": with_proctap,
    "cspa": with_cspa,
    "Windows directly": with_windows(program_client),
    "game only (as built)": game_only,
}
WAYS: dict[str, Way] = {
    "whole PC (as built)": whole_pc,
    "whole PC, Windows directly": with_windows(pc_client),
    **PROGRAM_WAYS,
}


def listen(ways: dict[str, Way], pid: int, until: float, hold: bool) -> dict[str, Heard]:
    """Run every way at once, each on its own thread, and keep whatever each one got."""
    hold_at = until - SPAN[0] + 2 if hold else float("inf")
    heard = {name: Heard(hold_at=hold_at) for name in ways}

    def run(name: str) -> None:
        try:
            ways[name](pid, until, heard[name])
        except Exception as error:  # noqa: BLE001 (a way that fails is a result)
            at = time.perf_counter() - (until - SPAN[0])
            heard[name].notes.append(f"stopped at {at:.1f} s: {type(error).__name__}: {error}")

    threads = [threading.Thread(target=run, args=(name,)) for name in ways]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return heard


SPAN = [0.0]  # how long the current listen lasts, for reporting when a way stopped


def find(recording: np.ndarray, original: np.ndarray) -> tuple[int, float]:
    """Where in the original does this recording start, and how alike are they (0 to 1)?"""
    at = int(np.argmax(correlate(original, recording, mode="valid", method="fft")))
    piece = original[at : at + len(recording)]
    alike = recording @ piece / (np.linalg.norm(recording) * np.linalg.norm(piece) + 1e-12)
    return at, float(alike)


def left(heard: Heard) -> np.ndarray:
    return np.frombuffer(b"".join(heard.sound), np.float32)[::2]


def place_in(recording: np.ndarray, played: np.ndarray) -> tuple[int, int]:
    """Which played sample is the recording's first, and how often that changes (lost sound)."""
    middle = len(recording) // 2
    start, alike = find(recording[middle : middle + CHECK], played)
    if alike < 0.3:
        raise ValueError("does not contain the game's sound")
    start -= middle
    offsets = []
    for i in range(0, len(recording) - CHECK, CHECK):
        low = max(0, start + i - CHECK)  # allow for up to 100 ms of lost or repeated sound
        piece = played[low : start + i + 2 * CHECK]
        offsets.append(low + find(recording[i : i + CHECK], piece)[0] - i)
    return start, int(np.count_nonzero(np.diff(offsets)))


def ends(heard: Heard) -> np.ndarray:
    """How many frames had arrived by the end of each block."""
    return np.cumsum([len(sound) // 8 for sound in heard.sound])


def on_time(heard: Heard) -> float:
    """When frame 0 arrived, judged by the least late block, as capture itself judges."""
    return float(np.min(np.array(heard.arrivals) - ends(heard) / RATE))


def by_windows(heard: Heard) -> float:
    """When frame 0 was heard, according to the timestamps Windows put on the packets."""
    starts = ends(heard) - [len(sound) // 8 for sound in heard.sound]
    return float(np.median(np.array([m for _, _, m in heard.stamps]) * 1e-7 - starts / RATE))


def describe(heard: Heard, played: np.ndarray, times: np.ndarray) -> dict:
    recording, count = left(heard), ends(heard)
    start, jumps = place_in(recording, played)
    oldest = start + count - [len(sound) // 8 for sound in heard.sound]
    # A sample part of the way into a block the helper handed over is not due to be played
    # until its turn comes. Counting from the hand-over alone charged it up to 10 ms too much.
    due = times[oldest // BLOCK] + (oldest % BLOCK) / RATE
    latency = (np.array(heard.arrivals) - due) * 1000
    between = np.diff(heard.arrivals) * 1000
    clock = heard.arrivals[-1] - heard.arrivals[0] + len(heard.sound[0]) // 8 / RATE
    sizes = sorted({len(sound) // 8 for sound in heard.sound})
    return {
        "start": start,
        "jumps": jumps,
        "frames": f"{count[-1] / RATE:.2f} of {clock:.2f}",
        "sizes": "/".join(map(str, sizes[:4])) + ("..." if len(sizes) > 4 else ""),
        "between": " / ".join(f"{v:.1f}" for v in np.percentile(between, [50, 99, 100])),
        "latency": f"{np.median(latency):.1f}",
    }


def session(ways: dict[str, Way], seconds: float, wait: float = 0, linger: float = 0,
            hold: bool = False):
    """Start the game and the other program, listen, and return what was heard and played."""
    with tempfile.TemporaryDirectory() as folder:
        logs = [Path(folder) / "game.npy", Path(folder) / "other.npy"]
        length = seconds + 4 if not wait else 3.0
        players = [
            subprocess.Popen([sys.executable, __file__, "play", str(seed), str(length), str(log),
                              str(wait if seed == 1 else 0), str(linger if seed == 1 else 0)])
            for seed, log in enumerate(logs, 1)
        ]  # fmt: skip
        time.sleep(2)
        SPAN[0] = seconds
        heard = listen(ways, players[0].pid, time.perf_counter() + seconds, hold)
        for player in players:
            player.wait()
        return heard, noise(1, length)[:, 0], np.load(logs[0])


def starts(count: int = 5, seconds: float = 6) -> None:
    print("| Start | Way | Seconds of frames, of clock | Packet sizes | Between packets ms "
          "(median / p99 / max) | Lost or repeated | Latency ms | Behind the whole PC ms |")
    print("|---|---|---|---|---|---|---|---|")
    stamps = []
    for number in range(1, count + 1):
        heard, played, times = session(WAYS, seconds)
        facts = {}
        for name, one in heard.items():
            try:
                facts[name] = describe(one, played, times)
            except Exception as error:  # noqa: BLE001
                print(f"| {number} | {name} | failed: {error} {one.notes} |")
        base = "whole PC (as built)"
        for name, fact in facts.items():
            behind = (on_time(heard[name]) - on_time(heard[base])) * 1000
            behind -= (fact["start"] - facts[base]["start"]) / RATE * 1000
            print(f"| {number} | {name} | {fact['frames']} | {fact['sizes']} | {fact['between']} "
                  f"| {fact['jumps']} | {fact['latency']} | {behind:.1f} |", flush=True)
            if heard[name].notes:
                print(f"  notes for {name}: {heard[name].notes[:6]}")
        stamps.append(timestamps(number, heard, facts, base))
    print("\n| Start | Flags on the program's packets | Its place counts every frame? "
          "| Program: arrival after timestamp ms | Whole PC: arrival after timestamp ms "
          "| Gap predicted from Windows' timestamps: error ms (both streams direct) "
          "| The same, against the whole PC as built "
          "| Matching the two recordings: error, frames |")
    print("|---|---|---|---|---|---|---|---|")
    print("\n".join(stamps))


def timestamps(number: int, heard: dict[str, Heard], facts: dict, base: str) -> str:
    """Could Windows' own timestamps line the two streams up, with no matching of sound?"""
    game, pc = "Windows directly", "whole PC, Windows directly"
    if game not in facts or pc not in facts:
        return f"| {number} | not available |"
    flags = sorted({f for f, _, _ in heard[game].stamps})
    named = ", ".join("+".join(n for bit, n in FLAGS.items() if f & bit) or "none" for f in flags)
    places = np.array([p for _, p, _ in heard[game].stamps])
    counted = ends(heard[game]) - [len(sound) // 8 for sound in heard[game].sound]
    steady = "yes" if np.all(places - places[0] == counted) else f"no: {places[:4]}"
    truth = (facts[game]["start"] - facts[pc]["start"]) / RATE
    direct = (by_windows(heard[game]) - by_windows(heard[pc]) - truth) * 1000
    truth = (facts[game]["start"] - facts[base]["start"]) / RATE
    mixed = (by_windows(heard[game]) - on_time(heard[base]) - truth) * 1000
    ours, theirs = left(heard[game]), left(heard[base])
    middle = len(ours) // 2
    at, _ = find(ours[middle : middle + RATE], theirs)
    matched = (at - middle) - (facts[game]["start"] - facts[base]["start"])
    return (f"| {number} | {named} | {steady} | {stamp_facts(heard[game])} "
            f"| {stamp_facts(heard[pc])} | {direct:.2f} | {mixed:.2f} | {matched} |")  # fmt: skip


def stamp_facts(heard: Heard) -> str:
    """How long after its timestamp each packet arrived, and how evenly the timestamps run."""
    moments = np.array([m for _, _, m in heard.stamps]) * 1e-7
    after = (np.array(heard.arrivals) - moments) * 1000
    sizes = np.array([len(sound) // 8 for sound in heard.sound])
    uneven = np.abs(np.diff(moments) - sizes[:-1] / RATE).max() * 1000
    low, middle, high = np.percentile(after, [1, 50, 99])
    return f"{middle:.1f} ({low:.1f} to {high:.1f}), uneven by {uneven:.2f}"


def alone(seconds: float = 6) -> None:
    ways = {**PROGRAM_WAYS, "Windows directly, asking every 2 ms":
            with_windows(program_client, events=False)}  # fmt: skip
    print("| Way | Seconds of frames, of clock | Between packets ms (median / p99 / max) "
          "| Lost or repeated | Latency ms | CPU ms a second |")
    print("|---|---|---|---|---|---|")
    for name, way in ways.items():
        before = time.process_time()
        heard, played, times = session({name: way}, seconds)
        cpu = (time.process_time() - before) / seconds * 1000
        fact = describe(heard[name], played, times)
        print(f"| {name} | {fact['frames']} | {fact['between']} | {fact['jumps']} "
              f"| {fact['latency']} | {cpu:.1f} |", flush=True)
        if heard[name].notes:
            print(f"  notes: {heard[name].notes[:6]}")


def life() -> None:
    """The game is open and quiet for 3 s, plays for 3 s, is quiet for 3 s, then exits."""
    seconds = 12
    heard, _, _ = session(PROGRAM_WAYS, seconds, wait=5, linger=3)  # 2 s pass before listening
    print("Seconds 0-3: open, no sound yet. 3-6: playing. 6-9: quiet. 9-12: the game has exited.")
    print("| Way | Frames in each second (48000 is all of them) | Loudest in each second |")
    print("|---|---|---|")
    for name, one in heard.items():
        since = np.array(one.arrivals) - (one.arrivals[0] if one.arrivals else 0)
        sizes = np.array([len(sound) // 8 for sound in one.sound])
        peaks = np.array([np.abs(np.frombuffer(s, np.float32)).max() if s else 0
                          for s in one.sound])  # fmt: skip
        frames, loud = [], []
        for second in range(seconds):
            inside = (since >= second) & (since < second + 1)
            frames.append(str(int(sizes[inside].sum())))
            loud.append(f"{peaks[inside].max():.3f}" if inside.any() else "-")
        print(f"| {name} | {' '.join(frames)} | {' '.join(loud)} |")
        if one.notes:
            print(f"  notes: {one.notes[:8]}")


def stall() -> None:
    """Hold each listener up for 1.5 s, once. How much is lost, and who notices?"""
    ways = {**PROGRAM_WAYS,
            "Windows directly, 1 s buffer": with_windows(program_client, buffer_s=1)}  # fmt: skip
    heard, played, _ = session(ways, 7, hold=True)
    print("| Way | Seconds of frames, of clock | Silence put in ms | Sound moved by ms "
          "| What the way itself said | Found by our capture ms |")
    print("|---|---|---|---|---|---|")
    for name, one in heard.items():
        recording, places, silent = left(one), [], 0
        for i in range(0, len(recording) - CHECK, CHECK):
            piece = recording[i : i + CHECK]
            at, alike = find(piece, played)  # search everything: slow, sure
            silent += not piece.any()
            if alike > 0.3:
                places.append(at - i)
        # Above zero: that much sound is missing. Below zero: sound now comes that much later
        # than its frame number says.
        moved = (places[-1] - places[0]) / RATE * 1000
        clock = one.arrivals[-1] - one.arrivals[0] + BLOCK / RATE
        said = [f"{note} (x{n})" if n > 1 else note
                for note, n in collections.Counter(one.notes).items()]  # fmt: skip
        if one.stamps:
            sizes = np.array([len(sound) // 8 for sound in one.sound])
            moments = np.array([m for _, _, m in one.stamps]) * 1e-7
            jump = (np.diff(moments) - sizes[:-1] / RATE).clip(min=0).sum() * 1000
            flagged = sum(1 for f, _, _ in one.stamps if f & 1)
            said.append(f"'sound was lost' on {flagged} packets; timestamps jump {jump:.1f} ms")
        found = " + ".join(f"{gap / RATE * 1000:.0f}" for gap in gaps_found(one)) or "nothing"
        print(f"| {name} | {ends(one)[-1] / RATE:.2f} of {clock:.2f} | {silent * 100} "
              f"| {moved:.0f} | {'; '.join(said) or 'nothing'} | {found} |")


def timeline(heard: Heard, played: np.ndarray) -> str:
    """The stream as runs of packets: silence, or sound and how far it has moved since the start."""
    recording, runs, at = left(heard), [], None
    for n in range(len(recording) // BLOCK):
        piece = recording[n * BLOCK : (n + 1) * BLOCK]
        kind: object = "silence"
        if piece.any():
            if at is None:
                at = find(recording[n * BLOCK : n * BLOCK + CHECK], played)[0] - n * BLOCK
            low = max(0, at + n * BLOCK - 2 * RATE)  # look two seconds either way
            found, alike = find(piece, played[low : at + (n + 1) * BLOCK + 2 * RATE])
            kind = low + found - n * BLOCK if alike > 0.5 else "matches nothing"
            at = kind if alike > 0.5 else at
        if runs and runs[-1][0] == kind:
            runs[-1][1] += 1
        else:
            runs.append([kind, 1])
    first = next(kind for kind, _ in runs if not isinstance(kind, str))
    words = []
    for kind, count in runs:
        if isinstance(kind, str):
            words.append(f"{count} of {kind}")
            continue
        moved = round((kind - first) / RATE * 1000)
        state = f", {moved} ms missing" if moved > 0 else f", {-moved} ms late" if moved else ""
        words.append(f"{count} of sound{state}")
    return "; ".join(words)


def holds() -> None:
    """Hold the reader up between packets, or while one is checked out. What does Windows do?"""
    three = ((1.5, 0.3), (3, 0.3), (4.5, 0.3))
    cases = {f"between packets, {ms} ms": (((2, ms / 1000),), False) for ms in (20, 35, 50, 300)}
    cases["between packets, 300 ms three times"] = (three, False)
    cases |= {f"packet checked out, {ms} ms": (((2, ms / 1000),), True) for ms in (50, 150, 300)}
    cases["packet checked out, 300 ms three times"] = (three, True)
    ways = {name: with_windows(program_client, holds=held, inside=inside)
            for name, (held, inside) in cases.items()}  # fmt: skip
    heard, played, _ = session(ways, 6.5)
    print("| Hold-up | Packets in 6.5 s | The stream, in packets of 10 ms |")
    print("|---|---|---|")
    for name, one in heard.items():
        print(f"| {name} | {len(one.sound)} | {timeline(one, played)} |")


def gaps_found(heard: Heard) -> list[int]:
    """Give the blocks and their arrival times to the capture code already built."""
    gaps: list[int] = []
    capture = Capture(
        RingBuffer(), lambda kind, *_, **data: kind == "gap" and gaps.append(data["frames"])
    )
    for data, arrived in zip(heard.sound, heard.arrivals, strict=True):
        capture.on_block(data, arrived)
    return gaps


class SpatialClient(comtypes.IUnknown):
    """Only the part of Windows' spatial sound interface that says whether it is switched on."""

    _iid_ = comtypes.GUID("{BBF8E066-AAAA-49BE-9A4D-FD2A858EA27F}")
    _methods_ = [
        comtypes.COMMETHOD([], comtypes.HRESULT, "GetStaticObjectPosition",
                           (["in"], ctypes.c_uint32, "kind"),
                           (["in"], ctypes.c_void_p, "x"),
                           (["in"], ctypes.c_void_p, "y"),
                           (["in"], ctypes.c_void_p, "z")),
        comtypes.COMMETHOD([], comtypes.HRESULT, "GetNativeStaticObjectTypeMask",
                           (["out"], ctypes.POINTER(ctypes.c_uint32), "mask")),
        comtypes.COMMETHOD([], comtypes.HRESULT, "GetMaxDynamicObjectCount",
                           (["out"], ctypes.POINTER(ctypes.c_uint32), "count")),
    ]  # fmt: skip


def spatial_sound() -> str:
    """Ask Windows whether virtual surround, such as Windows Sonic, is on for the output."""
    try:
        client = AudioUtilities.GetSpeakers()._dev.Activate(SpatialClient._iid_, 23, None)
        client = client.QueryInterface(SpatialClient)
        return (f"{client.GetMaxDynamicObjectCount()} moving sounds allowed, "
                f"speaker mask {client.GetNativeStaticObjectTypeMask():#x}")  # fmt: skip
    except comtypes.COMError as error:
        return f"Windows refused: {error}"


def play_surround(channels: list[int], seconds: float = 6) -> None:
    """Runs in its own process, as a surround game: different noise in each chosen channel."""
    client = AudioUtilities.GetSpeakers()._dev.Activate(IAudioClient._iid_, 23, None)
    client = client.QueryInterface(IAudioClient)
    client.Initialize(0, 0, 10_000_000, 0, windows.sound_format(8), None)
    output = client.GetService(windows.RenderClient._iid_).QueryInterface(windows.RenderClient)
    sound = np.zeros((4 * RATE, 8), np.float32)  # four seconds, repeated
    for channel in channels:
        sound[:, channel] = noise(100 + channel, 4)[:, 0]
    data, at = ctypes.c_void_p(), 0
    client.Start()
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        count = min(RATE - client.GetCurrentPadding(), len(sound) - at)
        if count:
            output.GetBuffer(count, ctypes.byref(data))
            ctypes.memmove(data.value, sound[at : at + count].tobytes(), count * 32)
            output.ReleaseBuffer(count, 0)
            at = (at + count) % len(sound)
        time.sleep(0.02)


def surround() -> None:
    """With virtual surround on: what reaches the game-only stream, and can it be matched?"""
    ways = {"pc": whole_pc, "game": with_windows(program_client)}
    cases = {"front left and right": "0,1", "all eight": "0,1,2,3,4,5,6,7", "centre": "2",
             "back left and right": "4,5", "side left and right": "6,7"}  # fmt: skip
    print("| The program plays noise in | Game-only stream dB | Whole PC dB "
          "| Best match, 0 to 1 | Next best match |")
    print("|---|---|---|---|---|")
    for name, channels in cases.items():
        player = subprocess.Popen([sys.executable, __file__, "play_surround", channels])
        time.sleep(2.5)
        SPAN[0] = 3
        heard = listen(ways, player.pid, time.perf_counter() + 3, False)
        player.wait()
        game, pc = left(heard["game"]), left(heard["pc"])
        middle = len(game) // 2
        piece = game[middle : middle + RATE]
        span = pc[middle - 9_600 : middle + RATE + 9_600]  # up to 200 ms either way
        match = np.abs(correlate(span, piece, mode="valid", method="fft"))
        power = np.convolve(span**2, np.ones(RATE), "valid")
        match /= np.sqrt(power) * np.linalg.norm(piece) + 1e-12
        best = int(match.argmax())
        rest = match.copy()
        rest[max(0, best - 48) : best + 48] = 0  # anything within 1 ms is the same peak
        level = [20 * np.log10(np.sqrt(np.mean(x**2)) + 1e-12) for x in (game, pc)]
        print(f"| {name} | {level[0]:.0f} | {level[1]:.0f} | {match[best]:.2f} "
              f"| {rest.max():.2f} |", flush=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["play"]:
        play(int(sys.argv[2]), float(sys.argv[3]), Path(sys.argv[4]),
             float(sys.argv[5]), float(sys.argv[6]))  # fmt: skip
        sys.exit()
    if sys.argv[1:2] == ["play_surround"]:
        sys.exit(play_surround([int(channel) for channel in sys.argv[2].split(",")]))
    print("Virtual surround:", spatial_sound())
    playing = [s.Process.name() for s in AudioUtilities.GetAllSessions() if s.Process and s.State]
    print("Other programs playing:", playing or "none")
    modes = {"alone": alone, "life": life, "stall": stall, "holds": holds, "surround": surround}
    modes.get("".join(sys.argv[1:2]), starts)()
