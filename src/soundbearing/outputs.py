"""Which output the game is playing on, so that the whole PC's sound is taken from there.

Windows mixes sound for one output at a time. A game that moves to a headset leaves the
monitor's mix silent, and nothing says so. The reasons for following the game, and not the
default output, are in docs/decisions/0013-output-changes.md.
"""

from dataclasses import dataclass

import comtypes
from pycaw.api.audiopolicy import IAudioSessionControl2, IAudioSessionManager2
from pycaw.api.mmdeviceapi import IMMDeviceEnumerator
from pycaw.constants import DEVICE_STATE, CLSID_MMDeviceEnumerator, EDataFlow, ERole
from pycaw.pycaw import AudioUtilities

_RUNNING = 1  # Windows' state for sound that a program is sending now, silent or not


@dataclass(frozen=True)
class Outputs:
    """What Windows says about the outputs at one moment. Each is known by Windows' id for it."""

    present: tuple[str, ...]  # those plugged in and switched on
    default: str | None  # where a program that does not choose will play. None if none present
    playing: tuple[str, ...]  # those the game is sending sound to now


def choose(seen: Outputs, on: str | None) -> str | None:
    """The output to listen on, given the one being listened on now. None if there is none.

    The game decides, not the default: plugging in a headset changes the default, and a game
    may go on playing where it was.
    """
    if on in seen.playing:
        return on
    if seen.playing:
        return seen.default if seen.default in seen.playing else seen.playing[0]
    # The game is silent or has not started. Nothing says where it will play, so stay.
    return on if on in seen.present else seen.default


def _enumerator() -> IMMDeviceEnumerator:
    return comtypes.CoCreateInstance(
        CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, comtypes.CLSCTX_INPROC_SERVER
    )


def look(pid: int) -> Outputs:
    """Ask Windows which outputs there are, and which of them this program is playing on.

    Only the program itself counts, not programs that it started. Takes about 3 ms. The
    thread that calls this must have been made ready for Windows' objects (CoInitializeEx).
    """
    enumerator = _enumerator()
    try:
        # The default for games, which Windows calls the console.
        ours = enumerator.GetDefaultAudioEndpoint(EDataFlow.eRender.value, ERole.eConsole.value)
        default = ours.GetId()
    except comtypes.COMError:
        default = None  # nothing is plugged in
    present, playing = [], []
    found = enumerator.EnumAudioEndpoints(EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value)
    for n in range(found.GetCount()):
        output = found.Item(n)
        present.append(output.GetId())
        manager = output.Activate(IAudioSessionManager2._iid_, comtypes.CLSCTX_ALL, None)
        programs = manager.QueryInterface(IAudioSessionManager2).GetSessionEnumerator()
        for i in range(programs.GetCount()):
            program = programs.GetSession(i).QueryInterface(IAudioSessionControl2)
            if program.GetProcessId() == pid and program.GetState() == _RUNNING:
                playing.append(present[-1])
                break
    return Outputs(tuple(present), default, tuple(playing))


def name(output: str) -> str:
    """The name Windows shows for an output, which is how the capture library knows it."""
    return AudioUtilities.CreateDevice(_enumerator().GetDevice(output)).FriendlyName
