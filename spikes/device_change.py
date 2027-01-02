"""Phase 1: what happens to the two streams when the PC's output changes?

Throwaway. A helper program plays faint noise as "the game". Four seconds in, the default
output is switched to another device, and four seconds later it is switched back. Both sources
run as built, into the pipeline as built, and what each stream delivered is laid out
afterwards: sound, silence, and how much went missing.

The first three cases are the tool before it followed the game, and a prototype. The last two
are the tool as now built.

The default is switched through the interface that the Windows sound settings use, which
Microsoft does not document (pycaw wraps it). Only the defaults for ordinary sound and for
media are switched. The one for calls is left alone. Both are put back at the end, whatever
happens.

Usage: python device_change.py          (faint hiss on two devices, about 2 minutes)
       python device_change.py devices  (no sound: lists the devices and changes nothing)
       python device_change.py unplug   (faint hiss, 45 s, on the second output: unplug it
                                         after about 10 s, and plug it in again 10 s later)
       python device_change.py cost     (no sound: what one question to Windows costs)
"""

import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np
import pyaudiowpatch as pa
from game_stream import BLOCK, RATE, Heard, noise, spatial_sound, timeline
from pycaw.callbacks import MMNotificationClient
from pycaw.constants import EDataFlow, ERole
from pycaw.pycaw import AudioUtilities, IAudioMeterInformation, IAudioSessionControl2

from soundbearing import outputs as asking
from soundbearing.capture import WholePcSource
from soundbearing.game_source import GameSource
from soundbearing.pipeline import Pipeline

ROLES = (ERole.eConsole, ERole.eMultimedia)  # ordinary sound and media, but not calls
BEFORE, BETWEEN, AFTER = 4, 4, 4  # seconds: on the first device, on the other, back again
UNPLUG = 40  # seconds in which somebody pulls the plug and puts it back
# name: does the game move to the new device? Does the tool open its capture again whenever
# the default changes, as the first prototype did? Does it follow the game, as now built?
CASES = {
    "The game stays where it was": (False, False, False),
    "The game moves to the new device": (True, False, False),
    "The game moves, and the tool opens its capture again": (True, True, False),
    "The game stays, and the tool follows the game": (False, False, True),
    "The game moves, and the tool follows the game": (True, False, True),
}


def defaults() -> dict[ERole, str]:
    """Which device is the default for each kind of sound, by Windows' id for it."""
    enumerator = AudioUtilities.GetDeviceEnumerator()
    return {
        role: enumerator.GetDefaultAudioEndpoint(EDataFlow.eRender.value, role.value).GetId()
        for role in (*ROLES, ERole.eCommunications)
    }


def default() -> str:
    return defaults()[ERole.eMultimedia]


def outputs() -> dict[str, str]:
    """The outputs that are plugged in and switched on: Windows' id for each, and its name."""
    found = {}
    for device in AudioUtilities.GetAllDevices():
        is_output = device.id and device.id.startswith("{0.0.0")
        if is_output and device.state.name == "Active":
            found[device.id] = device.FriendlyName
    return found


def sessions() -> list[tuple[str, int, int, float]]:
    """Every program's sound on every output: the output's name, pid, state, loudness now."""
    found = []
    for device in AudioUtilities.GetAllDevices():
        if not (device.id and device.id.startswith("{0.0.0") and device.state.name == "Active"):
            continue
        listed = device.AudioSessionManager.GetSessionEnumerator()
        for n in range(listed.GetCount()):
            control = listed.GetSession(n).QueryInterface(IAudioSessionControl2)
            peak = control.QueryInterface(IAudioMeterInformation).GetPeakValue()
            found.append((device.FriendlyName, control.GetProcessId(), control.GetState(), peak))
    return found


def playing_on(pid: int) -> str:
    """Where Windows has this program's sound. A state of 1 means it is playing there now."""
    states = {0: "idle", 1: "playing", 2: "closed"}
    began = time.perf_counter()
    found = [f"{name.split(' (')[0]}: {states[state]}"
             for name, owner, state, _ in sessions() if owner == pid]  # fmt: skip
    took = (time.perf_counter() - began) * 1000
    return f"{', '.join(found) or 'nowhere'} (asking took {took:.1f} ms)"


def switch_to(device: str) -> None:
    AudioUtilities.SetDefaultDevice(device, list(ROLES))


def play(seed: int, seconds: float, log: Path, moves: bool) -> None:
    """Runs in its own process, as the game. Logs every block handed over, and every move."""
    sound, handed, position = noise(seed, seconds), [], [0]

    def callback(_in, frames, _time, _status):
        start = position[0]
        position[0] += frames
        handed.append((time.perf_counter(), start))
        block = sound[start : start + frames]
        return block.tobytes(), pa.paContinue if len(block) == frames else pa.paComplete

    def open_on_default():
        audio = pa.PyAudio()  # made afresh each time: it reads the list of devices only once
        device = audio.get_host_api_info_by_type(pa.paWASAPI)["defaultOutputDevice"]
        stream = audio.open(RATE, 2, pa.paFloat32, output=True, output_device_index=device,
                            frames_per_buffer=BLOCK, stream_callback=callback)  # fmt: skip
        return audio, stream

    on, moved = default(), []
    audio, stream = open_on_default()
    while position[0] < len(sound):
        time.sleep(0.02)
        if moves and default() != on:
            began, on = time.perf_counter(), default()
            try:
                stream.close()  # the device it was on may have been unplugged
                audio.terminate()
            except OSError:
                pass
            audio, stream = open_on_default()
            moved.append((began, time.perf_counter()))
    np.savez(log, handed=np.array(handed), moved=np.array(moved).reshape(-1, 2))
    stream.close()
    audio.terminate()


def laid_out(heard: Heard, played: np.ndarray) -> str:
    try:
        return timeline(heard, played)
    except StopIteration:
        return "none of the game's sound"


class Told(MMNotificationClient):
    """Notes everything Windows says about the outputs, and when."""

    def __init__(self) -> None:
        super().__init__()
        self.times: list[float] = []  # when the default for media changed
        self.said: list[tuple[float, str]] = []
        self.names = {device.id: device.FriendlyName for device in AudioUtilities.GetAllDevices()}

    def on_default_device_changed(self, flow, _flow_id, role, _role_id, device) -> None:
        if flow == "eRender" and role == "eMultimedia":
            self.times.append(time.perf_counter())
        if flow == "eRender":
            name = self.names.get(device, device)
            self.said.append((time.perf_counter(), f"default for {role[1:].lower()}: {name}"))

    def on_device_state_changed(self, device, new_state, _new_state_id) -> None:
        self.said.append((time.perf_counter(), f"{self.names.get(device, device)}: {new_state}"))

    def on_device_added(self, device) -> None:
        self.said.append((time.perf_counter(), f"added: {self.names.get(device, device)}"))

    def on_device_removed(self, device) -> None:
        self.said.append((time.perf_counter(), f"removed: {self.names.get(device, device)}"))


def one_case(number: int, name: str, other: str, folder: Path, unplug: bool = False) -> str:
    moves, reopens, follows = CASES[name]
    home = default()
    # Each step: how long to wait, then which device to make the default, if any.
    steps = ((BEFORE, other), (BETWEEN, home), (AFTER, None))
    if unplug:
        switch_to(other)
        steps = ((UNPLUG, None),)
    seconds = sum(wait for wait, _ in steps)
    log = folder / f"played{number}.npz"
    helper = [sys.executable, __file__, "play", str(number), str(seconds + 5), str(log)]
    playing = subprocess.Popen([*helper, str(int(moves))])  # the "game"
    time.sleep(3)

    heard = {"pc": Heard(), "game": Heard()}
    events: list[tuple[float, str, dict]] = []
    pipeline = Pipeline(lambda kind, _frame, _clock, **data: kind != "timed"
                        and events.append((time.perf_counter(), kind, data)))  # fmt: skip

    def taking(stream: str, on_block):
        def taken(data: bytes, arrived: float) -> None:
            heard[stream].take(data, arrived)
            on_block(data, arrived)

        return taken

    on_pc = taking("pc", pipeline.on_pc_block)
    told, seen, reopened, stop = Told(), [], [], threading.Event()
    enumerator = AudioUtilities.GetDeviceEnumerator()
    enumerator.RegisterEndpointNotificationCallback(told)
    whole_pc = [WholePcSource(on_pc, game=playing.pid if follows else None).__enter__()]

    problems: list[tuple[float, str]] = []

    def close_capture() -> None:
        whole_pc[0].__exit__(None, None, None)

    def open_capture() -> None:
        whole_pc[0] = WholePcSource(on_pc).__enter__()

    def watch() -> None:
        """Ask Windows 200 times a second which device is the default, as the tool might."""
        on = default()
        while not stop.wait(0.005):
            try:
                now = default()
            except OSError as error:  # no output at all
                now = f"none: {error}"
            if now == on:
                continue
            on = now
            seen.append(time.perf_counter())
            if not reopens:
                continue
            for step in (close_capture, open_capture):
                try:
                    step()
                except Exception as error:  # a device that has gone may refuse anything
                    problems.append((time.perf_counter(), f"{type(error).__name__}: {error}"))
            reopened.append((seen[-1], time.perf_counter()))

    def both() -> str:
        """Where the game's sound is, and where the tool is listening."""
        source = whole_pc[0]
        return (f"{playing_on(playing.pid)}. The tool listens on {source.output}, "
                f"error {source.error}")  # fmt: skip

    watcher = threading.Thread(target=watch)
    switched, where = [], []
    try:
        with GameSource(playing.pid, taking("game", pipeline.on_game_block)) as game:
            began = time.perf_counter()
            watcher.start()
            for wait, device in steps:
                if unplug:
                    for _ in range(wait // 4):  # look every four seconds
                        time.sleep(4)
                        where.append(f"at {time.perf_counter() - began:.0f} s, {both()}")
                    continue
                time.sleep(wait - 1)
                where.append(both())
                time.sleep(1)
                if device:
                    switched.append(time.perf_counter())
                    switch_to(device)
            ended, error = game.ended.is_set(), game.error
    finally:
        switch_to(home)
        stop.set()
        if watcher.is_alive():
            watcher.join()
        try:
            close_capture()
        except Exception as error:
            problems.append((time.perf_counter(), f"{type(error).__name__}: {error}"))
        enumerator.UnregisterEndpointNotificationCallback(told)
    try:
        playing.wait(timeout=30)
    except subprocess.TimeoutExpired:
        playing.kill()
        problems.append((time.perf_counter(), "the game did not finish, and was stopped"))
    saved = np.load(log) if log.exists() else {"moved": []}
    played = noise(number, seconds + 5)[:, 0]

    def at(moment: float) -> str:
        return f"{moment - began:.2f} s"

    def after_switch(moments: list[float]) -> str:
        """Each moment as milliseconds after the switch before it."""
        took = [(m - max(s for s in switched if s <= m)) * 1000 for m in moments]
        return ", ".join(f"{ms:.0f}" for ms in took) or "never"

    lines = [f"### {number}. {name}", ""]
    if unplug:
        lines += [f"- Windows said at {at(when)}: {what}" for when, what in told.said]
        found_at = ", ".join(at(s) for s in seen) or "no time"
        lines.append(f"- Asking found a new default at {found_at}")
        lines += [f"- Where Windows has the game's sound, {found}" for found in where]
    else:
        lines.append(f"Switched at {', '.join(at(s) for s in switched)}.")
        lines.append(f"- Windows said so after {after_switch(told.times)} ms; "
                     f"asking found out after {after_switch(seen)} ms")  # fmt: skip
        whens = ("before", "on the other device", "back again")
        for when, found in zip(whens, where, strict=True):
            lines.append(f"- Where Windows has the game's sound, {when}: {found}")
    lines += [f"- Problem at {at(when)}: {what}" for when, what in problems]
    for moved in saved["moved"]:
        lines.append(f"- The game began to move at {at(moved[0])}, and was playing again "
                     f"{(moved[1] - moved[0]) * 1000:.0f} ms later")  # fmt: skip
    for noticed, done in reopened:
        lines.append(f"- The tool began to open its capture again at {at(noticed)}, which took "
                     f"{(done - noticed) * 1000:.0f} ms")  # fmt: skip
    for stream, all_of_it in heard.items():
        count = sum(len(data) for data in all_of_it.sound) // 8
        between = np.diff(all_of_it.arrivals)
        longest = int(between.argmax())
        lines.append(
            f"- **{stream}:** {count / RATE:.2f} s of frames in "
            f"{all_of_it.arrivals[-1] - all_of_it.arrivals[0]:.2f} s. Longest wait between "
            f"blocks {between[longest] * 1000:.0f} ms, at {at(all_of_it.arrivals[longest])}. "
            f"In blocks of 10 ms: {laid_out(all_of_it, played)}"
        )
    for when, kind, data in events:
        facts = (f"{data['frames'] / 48:.0f} ms lost from {data['stream']}" if kind == "gap"
                 else f"offset {data['offset']}, score {data['score']}")  # fmt: skip
        lines.append(f"- Event at {at(when)}: {kind}, {facts}")
    lines.append(f"- The game-only source: ended {ended}, error {error}")
    return "\n".join(lines)


def devices() -> tuple[str, str]:
    """Print what is there. Returns the default for ordinary sound, and the one to switch to."""
    names, now = outputs(), defaults()
    print(f"Virtual surround: {spatial_sound()}")
    for role, device in now.items():
        print(f"Default for {role.name[1:].lower()}: {names.get(device, device)}")
    home = now[ERole.eMultimedia]
    others = [device for device in names if device != home]
    print(f"Other outputs switched on: {[names[device] for device in others] or 'none'}")
    loud = [f"pid {pid} on {name}" for name, pid, _, peak in sessions() if peak > 0]
    print(f"Programs making sound now: {loud or 'none'}")
    if now[ERole.eConsole] != home or not others:
        raise SystemExit("Needs one default for ordinary sound and media, and a second output.")
    return home, others[0]


def cost(times: int = 500) -> None:
    """What the tool pays each second to ask where the game is playing, and once for a name."""
    took, used = [], time.process_time()
    for _ in range(times):
        start = time.perf_counter()
        seen = asking.look(os.getpid())
        took.append((time.perf_counter() - start) * 1e3)
    used = (time.process_time() - used) * 1e3 / times
    median, p99 = np.percentile(took, [50, 99])
    print(f"Outputs switched on: {len(seen.present)}")
    print(f"Asked {times} times, ms: median {median:.2f}, 99th {p99:.2f}, worst {max(took):.2f}")
    print(f"Processor time for each: {used:.2f} ms")
    names = []
    for _ in range(20):
        start = time.perf_counter()
        asking.name(seen.default)
        names.append((time.perf_counter() - start) * 1e3)
    print(f"The name of an output, ms: median {np.median(names):.1f}, worst {max(names):.1f}")


def main() -> None:
    if sys.argv[1:] == ["cost"]:
        return cost()
    home, other = devices()
    if sys.argv[1:] == ["devices"]:
        return
    was = defaults()
    try:
        with tempfile.TemporaryDirectory() as folder:
            if sys.argv[1:] == ["unplug"]:
                name = list(CASES)[4]
                print("\n" + one_case(5, name, other, Path(folder), unplug=True), flush=True)
                return
            for number, name in enumerate(CASES, 1):
                print("\n" + one_case(number, name, other, Path(folder)), flush=True)
    finally:
        for _ in range(20):  # a device that was unplugged takes a moment to come back
            if set(was.values()) <= set(outputs()):
                break
            time.sleep(0.5)
        for role, device in was.items():
            if defaults()[role] != device:
                AudioUtilities.SetDefaultDevice(device, [role])
        print(f"\nDefaults put back as they were: {defaults() == was}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["play"]:
        play(int(sys.argv[2]), float(sys.argv[3]), Path(sys.argv[4]), sys.argv[5] == "1")
    else:
        main()
