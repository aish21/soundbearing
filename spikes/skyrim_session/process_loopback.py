"""Record one program with any number of channels, by asking Windows directly.

Throwaway. The capture libraries always ask for two channels. This asks for more, to find out
whether a surround mix can be recorded before Windows turns it into stereo.

Usage: python process_loopback.py check     (needs Windows Sonic on; plays very quiet tones)
"""

import ctypes
import subprocess
import sys
import threading
import time

import numpy as np

sys.coinit_flags = 0  # comtypes reads this on import: Windows answers on another thread
from comtypes import COMMETHOD, GUID, HRESULT, COMObject, IUnknown  # noqa: E402
from pycaw.api.audioclient import WAVEFORMATEX, IAudioClient  # noqa: E402
from pycaw.pycaw import AudioUtilities  # noqa: E402

RATE = 48_000
LAYOUTS = {2: 0x3, 6: 0x3F, 8: 0x63F}  # which speakers the channels stand for
NAMES = ("front left", "front right", "centre", "bass", "back left", "back right",
         "side left", "side right")  # fmt: skip
FLOAT = GUID("{00000003-0000-0010-8000-00AA00389B71}")


class Operation(IUnknown):
    _iid_ = GUID("{72A22D78-CDE4-431D-B8CC-843A71199B6D}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetActivateResult",
                  (["in"], ctypes.POINTER(HRESULT), "result"),
                  (["in"], ctypes.POINTER(ctypes.POINTER(IUnknown)), "interface")),
    ]  # fmt: skip


class Handler(IUnknown):
    _iid_ = GUID("{41D949AB-9862-444A-80F6-C261334DA5EB}")
    _methods_ = [
        COMMETHOD([], HRESULT, "ActivateCompleted", (["in"], ctypes.POINTER(Operation), "done"))
    ]


class Agile(IUnknown):
    _iid_ = GUID("{94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90}")
    _methods_ = []


class CaptureClient(IUnknown):
    _iid_ = GUID("{C8ADBD64-E71E-48A0-A4DE-185C395CD317}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetBuffer",
                  (["in"], ctypes.POINTER(ctypes.c_void_p), "data"),
                  (["in"], ctypes.POINTER(ctypes.c_uint32), "frames"),
                  (["in"], ctypes.POINTER(ctypes.c_uint32), "flags"),
                  (["in"], ctypes.c_void_p, "position"),
                  (["in"], ctypes.c_void_p, "counter")),
        COMMETHOD([], HRESULT, "ReleaseBuffer", (["in"], ctypes.c_uint32, "frames")),
        COMMETHOD([], HRESULT, "GetNextPacketSize",
                  (["in"], ctypes.POINTER(ctypes.c_uint32), "frames")),
    ]  # fmt: skip


class RenderClient(IUnknown):
    _iid_ = GUID("{F294ACFC-3146-4483-A7BF-ADDCA7C260E2}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetBuffer",
                  (["in"], ctypes.c_uint32, "frames"),
                  (["in"], ctypes.POINTER(ctypes.c_void_p), "data")),
        COMMETHOD([], HRESULT, "ReleaseBuffer",
                  (["in"], ctypes.c_uint32, "frames"),
                  (["in"], ctypes.c_uint32, "flags")),
    ]  # fmt: skip


class Answer(COMObject):
    _com_interfaces_ = [Handler, Agile]

    def __init__(self) -> None:
        super().__init__()
        self.ready = threading.Event()

    def ActivateCompleted(self, _done: object) -> int:  # noqa: N802 (Windows chose the name)
        self.ready.set()
        return 0


class Extensible(ctypes.Structure):
    _pack_ = 1  # the library's own version is padded, which shifts the later fields
    _fields_ = [
        ("tag", ctypes.c_uint16),
        ("channels", ctypes.c_uint16),
        ("rate", ctypes.c_uint32),
        ("bytes_a_second", ctypes.c_uint32),
        ("frame_size", ctypes.c_uint16),
        ("bits", ctypes.c_uint16),
        ("extra_size", ctypes.c_uint16),
        ("valid_bits", ctypes.c_uint16),
        ("speakers", ctypes.c_uint32),
        ("kind", GUID),
    ]


class Target(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("pid", ctypes.c_uint32), ("mode", ctypes.c_uint32)]


class Variant(ctypes.Structure):
    _fields_ = [
        ("kind", ctypes.c_uint16),
        ("reserved", ctypes.c_uint16 * 3),
        ("size", ctypes.c_uint32),
        ("data", ctypes.c_void_p),
    ]


def sound_format(channels: int) -> object:
    size = 4 * channels
    wanted = Extensible(
        0xFFFE, channels, RATE, RATE * size, size, 32, 22, 32, LAYOUTS[channels], FLOAT
    )
    # pointer() keeps the structure alive; byref() would let Python free it before Windows reads it.
    return ctypes.cast(ctypes.pointer(wanted), ctypes.POINTER(WAVEFORMATEX))


def record(pid: int, until: float, channels: int) -> list[tuple[float, np.ndarray]]:
    target = Target(1, pid, 0)  # listen to this program and the ones it started
    variant = Variant(65, (0, 0, 0), ctypes.sizeof(target), ctypes.addressof(target))
    answer, operation = Answer(), ctypes.POINTER(Operation)()
    activate = ctypes.windll.mmdevapi.ActivateAudioInterfaceAsync
    activate.restype = HRESULT
    handler = answer.QueryInterface(Handler)
    activate(ctypes.c_wchar_p(r"VAD\Process_Loopback"), ctypes.byref(IAudioClient._iid_),
             ctypes.byref(variant), handler, ctypes.byref(operation))  # fmt: skip
    if not answer.ready.wait(5):
        raise OSError("Windows did not answer")
    result, interface = HRESULT(), ctypes.POINTER(IUnknown)()
    operation.GetActivateResult(ctypes.byref(result), ctypes.byref(interface))
    client = interface.QueryInterface(IAudioClient)

    wanted = sound_format(channels)
    client.Initialize(0, 0x20000, 2_000_000, 0, wanted, None)  # shared, loopback, 0.2 s
    source = client.GetService(CaptureClient._iid_).QueryInterface(CaptureClient)
    client.Start()
    blocks, data = [], ctypes.c_void_p()
    frames, flags, waiting = ctypes.c_uint32(), ctypes.c_uint32(), ctypes.c_uint32()
    while time.perf_counter() < until:
        source.GetNextPacketSize(ctypes.byref(waiting))
        if not waiting.value:
            time.sleep(0.002)
            continue
        source.GetBuffer(ctypes.byref(data), ctypes.byref(frames), ctypes.byref(flags), None, None)
        count = frames.value * channels
        samples = np.ctypeslib.as_array((ctypes.c_float * count).from_address(data.value)).copy()
        blocks.append((time.perf_counter(), samples.reshape(-1, channels)))
        source.ReleaseBuffer(frames.value)
    client.Stop()
    return blocks


def play(seconds: float = 6) -> None:
    """Act as a surround game: 300 Hz in the first channel, 600 Hz in the second, and so on."""
    client = AudioUtilities.GetSpeakers()._dev.Activate(IAudioClient._iid_, 23, None)
    client = client.QueryInterface(IAudioClient)
    client.Initialize(0, 0, 10_000_000, 0, sound_format(8), None)
    output = client.GetService(RenderClient._iid_).QueryInterface(RenderClient)
    moments = np.arange(RATE) / RATE  # whole cycles of every tone, so it can repeat
    tones = 0.003 * np.sin(2 * np.pi * 300 * np.outer(moments, np.arange(1, 9)))
    tones, data, at = tones.astype(np.float32), ctypes.c_void_p(), 0
    client.Start()
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        count = min(RATE - client.GetCurrentPadding(), RATE - at)
        if count:
            output.GetBuffer(count, ctypes.byref(data))
            ctypes.memmove(data.value, tones[at : at + count].tobytes(), count * 32)
            output.ReleaseBuffer(count, 0)
            at = (at + count) % RATE
        time.sleep(0.05)


def check() -> None:
    player = subprocess.Popen([sys.executable, __file__, "play"])
    time.sleep(2.5)
    sound = np.concatenate([b for _, b in record(player.pid, time.perf_counter() + 1.5, 8)])
    spectrum = np.abs(np.fft.rfft(sound[-RATE:], axis=0))  # one second, so each bin is 1 Hz
    for i, name in enumerate(NAMES):
        found = int(spectrum[:, i].argmax())
        heard = f"{found} Hz" if spectrum[found, i] > 1 else "nothing"
        print(f"{name}: played {300 * (i + 1)} Hz, recorded {heard}")
    player.wait()


if __name__ == "__main__":
    play() if sys.argv[1:] == ["play"] else check()
