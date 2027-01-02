"""Delivers the sound of one program alone, by asking Windows for it directly.

The reasons for this design are in docs/decisions/0012-game-only-stream.md. The classes in
capitals copy Microsoft's documentation, and can be looked up there by name.
"""

import contextlib
import ctypes
import threading
import time
from ctypes import POINTER, c_int32, c_uint16, c_uint32, c_uint64, c_void_p, wintypes

import comtypes
from comtypes import COMMETHOD, GUID, HRESULT, STDMETHOD, COMObject, IUnknown

from soundbearing.capture import OnBlock

# A packet may stay checked out from Windows this long and no longer. Up to 150 ms did no
# harm when measured; at 300 ms the stream came back in fragments, and then ran late.
SPOILED_S = 0.15

_copy = ctypes.string_at  # a name of its own, so that a test can hold a packet up here


class WAVEFORMATEX(ctypes.Structure):
    _pack_ = 1
    _fields_ = [
        ("wFormatTag", c_uint16),
        ("nChannels", c_uint16),
        ("nSamplesPerSec", c_uint32),
        ("nAvgBytesPerSec", c_uint32),
        ("nBlockAlign", c_uint16),
        ("wBitsPerSample", c_uint16),
        ("cbSize", c_uint16),
    ]


class AUDIOCLIENT_ACTIVATION_PARAMS(ctypes.Structure):  # noqa: N801
    _fields_ = [
        ("ActivationType", c_uint32),
        ("TargetProcessId", c_uint32),
        ("ProcessLoopbackMode", c_uint32),
    ]


class PROPVARIANT(ctypes.Structure):
    """Only the form used here: a pointer to some bytes, and how many there are."""

    _fields_ = [
        ("vt", c_uint16),
        ("reserved", c_uint16 * 3),
        ("cbSize", c_uint32),
        ("pBlobData", c_void_p),
    ]


class IAudioClient(IUnknown):
    _iid_ = GUID("{1CB9AD4C-DBFA-4C32-B178-C2F568A703B2}")
    _methods_ = [
        COMMETHOD([], HRESULT, "Initialize",
                  (["in"], c_uint32, "ShareMode"),
                  (["in"], c_uint32, "StreamFlags"),
                  (["in"], ctypes.c_int64, "hnsBufferDuration"),
                  (["in"], ctypes.c_int64, "hnsPeriodicity"),
                  (["in"], POINTER(WAVEFORMATEX), "pFormat"),
                  (["in"], POINTER(GUID), "AudioSessionGuid")),
        # Windows finds a method by its place in this list, so the unused ones keep theirs.
        STDMETHOD(HRESULT, "GetBufferSize"),
        STDMETHOD(HRESULT, "GetStreamLatency"),
        STDMETHOD(HRESULT, "GetCurrentPadding"),
        STDMETHOD(HRESULT, "IsFormatSupported"),
        STDMETHOD(HRESULT, "GetMixFormat"),
        STDMETHOD(HRESULT, "GetDevicePeriod"),
        COMMETHOD([], HRESULT, "Start"),
        COMMETHOD([], HRESULT, "Stop"),
        STDMETHOD(HRESULT, "Reset"),
        COMMETHOD([], HRESULT, "SetEventHandle", (["in"], wintypes.HANDLE, "eventHandle")),
        COMMETHOD([], HRESULT, "GetService",
                  (["in"], POINTER(GUID), "riid"),
                  (["out"], POINTER(POINTER(IUnknown)), "ppv")),
    ]  # fmt: skip


class IAudioCaptureClient(IUnknown):
    _iid_ = GUID("{C8ADBD64-E71E-48A0-A4DE-185C395CD317}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetBuffer",
                  (["out"], POINTER(c_void_p), "ppData"),
                  (["out"], POINTER(c_uint32), "pNumFramesToRead"),
                  (["out"], POINTER(c_uint32), "pdwFlags"),
                  (["in"], POINTER(c_uint64), "pu64DevicePosition"),
                  (["in"], POINTER(c_uint64), "pu64QPCPosition")),
        COMMETHOD([], HRESULT, "ReleaseBuffer", (["in"], c_uint32, "NumFramesRead")),
        COMMETHOD([], HRESULT, "GetNextPacketSize",
                  (["out"], POINTER(c_uint32), "pNumFramesInNextPacket")),
    ]  # fmt: skip


class IActivateAudioInterfaceAsyncOperation(IUnknown):
    _iid_ = GUID("{72A22D78-CDE4-431D-B8CC-843A71199B6D}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetActivateResult",
                  (["out"], POINTER(c_int32), "activateResult"),
                  (["out"], POINTER(POINTER(IUnknown)), "activatedInterface")),
    ]  # fmt: skip


class IActivateAudioInterfaceCompletionHandler(IUnknown):
    _iid_ = GUID("{41D949AB-9862-444A-80F6-C261334DA5EB}")
    _methods_ = [
        COMMETHOD([], HRESULT, "ActivateCompleted",
                  (["in"], POINTER(IActivateAudioInterfaceAsyncOperation), "activateOperation")),
    ]  # fmt: skip


class IAgileObject(IUnknown):
    """Carries no methods. It promises Windows that the object may be called on any thread."""

    _iid_ = GUID("{94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90}")
    _methods_ = []


class _Answered(COMObject):
    """Windows prepares the stream on a thread of its own, and calls this when it is ready."""

    _com_interfaces_ = [IActivateAudioInterfaceCompletionHandler, IAgileObject]

    def __init__(self) -> None:
        super().__init__()
        self.ready = threading.Event()

    def ActivateCompleted(self, _operation: object) -> int:  # noqa: N802 (Windows chose the name)
        self.ready.set()
        return 0


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.CreateEventW.restype = wintypes.HANDLE
_kernel32.CreateEventW.argtypes = [c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.OpenProcess.restype = wintypes.HANDLE
_kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
_kernel32.WaitForMultipleObjects.restype = wintypes.DWORD
_kernel32.WaitForMultipleObjects.argtypes = [
    wintypes.DWORD, POINTER(wintypes.HANDLE), wintypes.BOOL, wintypes.DWORD,
]  # fmt: skip
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

_mmdevapi = ctypes.WinDLL("mmdevapi")
_mmdevapi.ActivateAudioInterfaceAsync.restype = HRESULT
_mmdevapi.ActivateAudioInterfaceAsync.argtypes = [
    wintypes.LPCWSTR,
    POINTER(GUID),
    POINTER(PROPVARIANT),
    POINTER(IActivateAudioInterfaceCompletionHandler),
    POINTER(POINTER(IActivateAudioInterfaceAsyncOperation)),
]

_SYNCHRONIZE = 0x0010_0000  # the right to wait for a process to exit, and nothing more
_PROCESS_LOOPBACK, _VT_BLOB = 1, 65
_LOOPBACK, _EVENT_CALLBACK = 0x0002_0000, 0x0004_0000
_SILENT = 0x2
_IEEE_FLOAT = 3


def _activate(pid: int) -> "IAudioClient":
    """Ask Windows for a stream of this program's sound, and of any program it started."""
    params = AUDIOCLIENT_ACTIVATION_PARAMS(_PROCESS_LOOPBACK, pid, 0)
    wrapped = PROPVARIANT(_VT_BLOB, (0, 0, 0), ctypes.sizeof(params), ctypes.addressof(params))
    answered = _Answered()
    operation = POINTER(IActivateAudioInterfaceAsyncOperation)()
    _mmdevapi.ActivateAudioInterfaceAsync(
        r"VAD\Process_Loopback",
        ctypes.byref(IAudioClient._iid_),
        ctypes.byref(wrapped),
        answered.QueryInterface(IActivateAudioInterfaceCompletionHandler),
        ctypes.byref(operation),
    )
    if not answered.ready.wait(5):
        raise OSError("Windows did not answer the request for the program's sound")
    result, interface = operation.GetActivateResult()
    if result < 0:
        raise OSError(f"Windows refused the program's sound: error {result & 0xFFFFFFFF:#010x}")
    return interface.QueryInterface(IAudioClient)


class GameSource:
    """Delivers the sound of one program, and of any it started, in blocks of 10 ms.

    Windows sends zeros while the program is quiet, so blocks never stop and no silent
    stream is needed. `ended` is set when no more will come: the program has exited, or the
    stream failed, in which case `error` says how.
    """

    def __init__(
        self,
        pid: int,
        on_block: OnBlock,
        rate: int = 48_000,
        block_frames: int = 480,
        channels: int = 2,
    ) -> None:
        self._pid = pid
        self._on_block = on_block
        self._rate, self._channels = rate, channels
        self._frame_bytes = channels * 4
        self._block_bytes = block_frames * self._frame_bytes
        self._pending = b""
        self._opened = threading.Event()
        self._stopping = False
        self.ended = threading.Event()
        self.error: Exception | None = None

    def __enter__(self) -> "GameSource":
        self._thread = threading.Thread(target=self._run, name="game-source", daemon=True)
        self._thread.start()
        self._opened.wait()
        if self.error:
            self._thread.join()
            raise self.error
        return self

    def __exit__(self, *_exc) -> None:
        self._stopping = True
        self._thread.join()

    def _run(self) -> None:
        # Everything that touches Windows' sound objects happens on this one thread.
        comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        process = _kernel32.OpenProcess(_SYNCHRONIZE, False, self._pid)
        ready = _kernel32.CreateEventW(None, False, False, None)
        try:
            if not process:
                raise ProcessLookupError(f"no program with process id {self._pid} can be opened")
            while self._listen(process, ready):
                self._pending = b""  # the stream was spoiled: open a fresh one
        except Exception as error:  # noqa: BLE001 (kept for whoever is using the source)
            # Without its traceback, which would keep Windows' objects alive past this thread.
            self.error = error.with_traceback(None)
        finally:
            self.ended.set()
            self._opened.set()
            _kernel32.CloseHandle(ready)
            if process:
                _kernel32.CloseHandle(process)
            comtypes.CoUninitialize()

    def _listen(self, process: int, ready: int) -> bool:
        """Read one stream until told to stop. True means it was spoiled and must be reopened."""
        wanted = WAVEFORMATEX(_IEEE_FLOAT, self._channels, self._rate,
                              self._rate * self._frame_bytes, self._frame_bytes, 32, 0)  # fmt: skip
        client = _activate(self._pid)
        # Shared with other programs; 0.2 s of room, in units of 100 ns.
        client.Initialize(0, _LOOPBACK | _EVENT_CALLBACK, 2_000_000, 0, ctypes.byref(wanted), None)
        client.SetEventHandle(ready)
        source = client.GetService(IAudioCaptureClient._iid_).QueryInterface(IAudioCaptureClient)
        client.Start()
        self._opened.set()
        either = (wintypes.HANDLE * 2)(ready, process)
        try:
            while not self._stopping:
                # Windows signals `ready` for each packet. Waiting costs nothing meanwhile.
                if _kernel32.WaitForMultipleObjects(2, either, False, 100) == 1:
                    return False  # the program has exited
                while source.GetNextPacketSize():
                    taken = time.perf_counter()
                    data, frames, flags = source.GetBuffer(None, None)
                    size = frames * self._frame_bytes
                    packet = bytes(size) if flags & _SILENT else _copy(data, size)
                    # Hand the packet back before doing anything else. Held up here, Windows
                    # spoils the stream; held up anywhere else, it only drops sound, and
                    # Capture finds that from the count of frames.
                    source.ReleaseBuffer(frames)
                    arrived = time.perf_counter()
                    if arrived - taken > SPOILED_S:
                        return True
                    self._deliver(packet, arrived)
            return False
        finally:
            with contextlib.suppress(comtypes.COMError):  # a stream that failed cannot be stopped
                client.Stop()

    def _deliver(self, packet: bytes, arrived: float) -> None:
        """Pass on whole blocks. Windows has always sent exactly one; nothing promises it."""
        self._pending += packet
        while len(self._pending) >= self._block_bytes:
            block = self._pending[: self._block_bytes]
            self._pending = self._pending[self._block_bytes :]
            self._on_block(block, arrived)
