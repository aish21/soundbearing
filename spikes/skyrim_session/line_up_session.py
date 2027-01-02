"""Phase 1: does lining the two streams up work on real game sound?

Throwaway. Records one unbroken session of both streams while Skyrim is taken through several
scenes, and then judges every second of it. Nobody knows the true offset of real game sound in
advance, but it cannot change unless sound is lost. So it is measured with pieces eight times
longer than the pipeline uses, and every one-second answer is then held against that.

Usage: python line_up_session.py record OUT_DIR     (Skyrim at its main menu; about 10 minutes)
       python line_up_session.py rehearse OUT_DIR   (no game: a helper's faint hiss, 30 seconds)
       python line_up_session.py analyse OUT_DIR    (no game, no sound: reads the recording)

OUT_DIR receives recordings of the game, so it must be outside the repository and OneDrive.
"""

import json
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path

import numpy as np

from soundbearing.capture import WholePcSource
from soundbearing.events import EventLog
from soundbearing.game_source import GameSource
from soundbearing.line_up import APART, CLEAR, ENOUGH, PIECE, SEARCH, Fit, fit
from soundbearing.pipeline import Pipeline
from soundbearing.recording import Recorder, Recording

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
RATE = 48_000
LONG = 8 * PIECE  # the length of piece that the truth is measured with
STEAM = "3103f"  # FXSteamJet: a steady hiss


def capture(out: Path, pid: int) -> None:
    """Runs in its own process, so that driving the game never holds capture up."""
    with EventLog(out / "live.jsonl") as log, Recorder(out / "session.sbrec") as recorder:
        pipeline = Pipeline(log.emit, recorder)
        with WholePcSource(pipeline.on_pc_block), GameSource(pid, pipeline.on_game_block) as game:
            (out / "started").touch()
            while not (out / "stop").exists() and not game.ended.is_set():
                time.sleep(0.2)
        if game.error:
            raise game.error


class Session:
    """Starts the capture, and notes when each scene began and ended, on the shared clock."""

    def __init__(self, out: Path, pid: int) -> None:
        self._out, self._scenes = out, []
        for name in ("stop", "started"):
            (out / name).unlink(missing_ok=True)
        self._capture = subprocess.Popen([sys.executable, __file__, "capture", str(out), str(pid)])
        while not (out / "started").exists():
            if self._capture.poll() is not None:
                raise SystemExit("Capture did not start")
            time.sleep(0.1)

    def scene(self, name: str, begin: float, end: float) -> None:
        if self._capture.poll() is not None:
            raise SystemExit("Capture stopped early")
        self._scenes.append({"name": name, "begin": begin, "end": end})
        (self._out / "scenes.json").write_text(json.dumps(self._scenes, indent=1))
        print(f"Recorded: {name}, {end - begin:.0f} s", flush=True)

    def close(self) -> None:
        (self._out / "stop").touch()
        self._capture.wait(30)


def rehearse(out: Path) -> None:
    hiss = [sys.executable, str(HERE.parent / "02_capture.py"), "play", "1", "30"]
    playing = subprocess.Popen([*hiss, str(out / "played.npy")])
    time.sleep(3)
    session = Session(out, playing.pid)
    for name in ("hiss, first half", "hiss, second half"):
        begin = time.perf_counter()
        time.sleep(10)
        session.scene(name, begin, time.perf_counter())
    session.close()
    playing.wait()


def record(out: Path) -> None:
    import game

    def still(seconds: float) -> None:
        time.sleep(seconds)

    def walking(seconds: float) -> None:
        end = time.perf_counter() + seconds
        try:
            while time.perf_counter() < end:
                game.require_focus()
                game.send("w", True)
                time.sleep(3)
                game.send("w", False)
                time.sleep(1)
        finally:
            game.send("w", False)

    def undisturbed(name: str, seconds: float, during=still) -> None:
        def listen() -> tuple[float, float]:
            begin = time.perf_counter()
            during(seconds)
            return begin, time.perf_counter()

        session.scene(name, *game.undisturbed(listen))
        game.screenshot().save(str(out / f"{name}.png"))

    game.bring_forward()
    session = Session(out, game.process_id())
    try:
        # The main menu: music and nothing else. Its menu would be mistaken for the pause menu,
        # so only the focus is watched here.
        lost, done = threading.Event(), threading.Event()

        def watch() -> None:
            while not done.wait(0.05):
                if not game.has_focus():
                    lost.set()

        watcher = threading.Thread(target=watch)
        watcher.start()
        begin = time.perf_counter()
        time.sleep(45)
        done.set()
        watcher.join()
        if not lost.is_set():
            session.scene("main menu music", begin, time.perf_counter())
            game.screenshot().save(str(out / "main menu music.png"))

        game.travel("riverwood")  # straight to the test room, the game stays silent
        game.travel("qasmoke")
        for _ in range(40):
            if game.question():
                game.answer_no()
                break
            time.sleep(1)
        game.console("tgm", "player.setpos x -443", "player.setpos y 2007",
                     f"player.placeatme {STEAM}", "player.setpos x -793")  # fmt: skip
        time.sleep(2)
        undisturbed("steam jet in a silent room", 40)
        game.travel("riverwood")
        game.console("set gamehour to 10")
        time.sleep(3)
        undisturbed("village, standing still", 60)
        undisturbed("village, walking", 45, walking)
        game.travel("riverwoodsleepinggiantinn")
        undisturbed("inn", 60)
        game.travel("bleakfallsbarrow01")
        undisturbed("dungeon", 60)
    finally:
        session.close()


def heard(out: Path) -> dict:
    """Replay the recording through the pipeline, keeping all the sound and what was noticed."""
    events, sound, at = [], ([], []), [0, 0]
    arrivals, rough = [], []
    pipeline = Pipeline(lambda kind, frame, _clock, **data: events.append((kind, frame, data)))

    def keeping(stream: int, take, ring):
        def on_block(data: bytes, arrived: float) -> None:
            take(data, arrived)
            while at[stream] < ring.written:
                chunk = ring.read(at[stream], min(ring.written - at[stream], ring.capacity))
                sound[stream].append(chunk.samples.sum(axis=1))
                at[stream] = chunk.end
            if stream:
                arrivals.append((arrived, ring.written))
                rough.append(pipeline.line_up.offset)

        return on_block

    on_pc = keeping(0, pipeline.on_pc_block, pipeline.pc)
    on_game = keeping(1, pipeline.on_game_block, pipeline.game)
    Recording(out / "session.sbrec").replay(on_pc, on_game)
    return {"events": events, "pc": np.concatenate(sound[0]), "game": np.concatenate(sound[1]),
            "arrivals": np.array(arrivals), "offsets": rough}  # fmt: skip


def judge(found: Fit | None, enough: float = ENOUGH, clear: float = CLEAR) -> str:
    """What the rule makes of one piece, given that the true place is SEARCH frames in."""
    if found is None:
        return "silent"
    if found.score < enough or found.score < clear * found.next_best:
        return "refused, though right" if abs(found.place - SEARCH) <= APART else "refused"
    return "right" if abs(found.place - SEARCH) <= 2 else (
        "near" if abs(found.place - SEARCH) <= APART else "WRONG")  # fmt: skip


def analyse(out: Path) -> None:
    session = heard(out)
    pc, game, events = session["pc"], session["game"], session["events"]
    arrivals, offsets = session["arrivals"], session["offsets"]
    gaps = sorted((frame if data["stream"] == "game" else frame - offsets[-1], data)
                  for kind, frame, data in events if kind == "gap")  # fmt: skip
    print(f"Recording: {len(game) / RATE:.0f} s. Lost sound: "
          + (", ".join(f"{d['stream']} {d['frames'] / 48:.0f} ms at {f / RATE:.0f} s"
                       for f, d in gaps) or "none"))  # fmt: skip
    built = [(frame, data) for kind, frame, data in events if kind == "lined_up"]
    print(f"As built, lined up {len(built)} times. Offsets found, and how often: "
          f"{dict(Counter(data['offset'] for _, data in built))}")  # fmt: skip

    def window(start: int, offset: int, length: int) -> np.ndarray | None:
        first = start + offset - SEARCH
        if first < 0 or first + length + 2 * SEARCH > len(pc) or start + length > len(game):
            return None
        return pc[first : first + length + 2 * SEARCH]

    def clear_of_gaps(start: int, length: int) -> bool:
        return not any(start - 2 * RATE < frame < start + length + RATE for frame, _ in gaps)

    # The truth: pieces of eight seconds, looked for around wherever the pipeline then stood.
    truth = {}
    for start in range(0, len(game) - LONG, LONG // 2):
        centre = offsets[min(np.searchsorted(arrivals[:, 1], start + LONG), len(offsets) - 1)]
        within = None if centre is None else window(start, centre, LONG)
        if within is None or not clear_of_gaps(start, LONG):
            continue
        found = fit(game[start : start + LONG].astype(float), within.astype(float))
        if found and found.clear:
            truth[start] = centre - SEARCH + found.place
    print(f"Truth, from {len(truth)} clear pieces of {LONG // RATE} s: offsets and how often: "
          f"{dict(Counter(truth.values()))}")  # fmt: skip
    if not truth:
        raise SystemExit("No piece of eight seconds could be placed")
    starts = np.array(sorted(truth))

    def true_offset(start: int) -> int:
        return truth[starts[np.abs(starts - start).argmin()]]

    wrong_built = [(frame, data["offset"], true_offset(frame - PIECE)) for frame, data in built
                   if data["offset"] != true_offset(frame - PIECE)]  # fmt: skip
    print(f"As built, answers that differ from the truth: {wrong_built or 'none'}")

    scenes = json.loads((out / "scenes.json").read_text())
    rules = {"as built": {}, "least score 0.05": {"enough": 0.05}, "no least score": {"enough": 0},
             "1.5 times the next best": {"clear": 1.5}}  # fmt: skip
    lengths = {"1 s": PIECE, "2 s": 2 * PIECE, "0.5 s": PIECE // 2}
    print("\n| Scene | Pieces | Silent | Right | Near | Wrong | Refused | of which the best place "
          "was right | Median score | Median next best | Longest wait for an answer, s |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    totals = {name: Counter() for name in [*rules, *lengths, "the sound itself"]}
    louder = (0, 10, 20, 30)  # how much louder than the game another program is made, in dB
    mixed = {(db, rule): Counter() for db in louder for rule in list(rules)[:3]}
    absent = {rule: [0, 0, 0.0] for rule in rules}  # pieces, accepted, the highest score accepted
    for scene in scenes:
        begin, end = (int(np.interp(scene[key], arrivals[:, 0], arrivals[:, 1]))
                      for key in ("begin", "end"))  # fmt: skip
        seen, scores, nexts, wait, longest = Counter(), [], [], 0, 0
        for start in range(begin, end - 2 * PIECE, PIECE):
            if not clear_of_gaps(start, 2 * PIECE):
                continue
            offset = true_offset(start)
            for name, length in lengths.items():
                within = window(start, offset, length)
                if within is None:
                    continue
                piece = game[start : start + length].astype(float)
                found = fit(piece, within.astype(float))
                totals[name][judge(found)] += 1
                if name != "1 s":
                    continue
                for rule, changes in rules.items():
                    totals[rule][judge(found, **changes)] += 1
                # The sound itself, and not its changes: what the comparison on made-up sounds
                # advised against. Adding each sample to those before it undoes the difference.
                plain = fit(np.cumsum(piece), np.cumsum(within.astype(float)))
                totals["the sound itself"][judge(plain)] += 1
                # Another program: the game's own sound from two and a half minutes away,
                # which is as real as sound gets and has nothing to do with this piece.
                far = (start + 150 * RATE) % (len(pc) - len(within))
                other = pc[far : far + len(within)].astype(float)
                level = np.sqrt(np.mean(within.astype(float) ** 2) / max(np.mean(other**2), 1e-20))
                for db in louder:
                    under = fit(piece, within + other * level * 10 ** (db / 20))
                    for rule in list(rules)[:3]:
                        mixed[db, rule][judge(under, **rules[rule])] += 1
                # The game's sound is not there at all: only sound from elsewhere in the
                # session. Eight other places for each piece. Any answer accepted is wrong.
                for place in range(8):
                    far = (start + (60 + 45 * place) * RATE) % (len(pc) - len(within))
                    alone = fit(piece, pc[far : far + len(within)].astype(float))
                    for rule, changes in rules.items():
                        absent[rule][0] += 1
                        if alone and judge(alone, **changes) in ("right", "near", "WRONG"):
                            absent[rule][1] += 1
                            absent[rule][2] = max(absent[rule][2], alone.score)
                verdict = judge(found)
                seen[verdict] += 1
                if found:
                    scores.append(found.score)
                    nexts.append(found.next_best)
                wait = 0 if verdict in ("right", "near", "WRONG") else wait + 1
                longest = max(longest, wait)
        refused = seen["refused"] + seen["refused, though right"]
        score, next_best = (np.median(values) if values else 0 for values in (scores, nexts))
        print(f"| {scene['name']} | {sum(seen.values())} | {seen['silent']} | {seen['right']} "
              f"| {seen['near']} | {seen['WRONG']} | {refused} | {seen['refused, though right']} "
              f"| {score:.2f} | {next_best:.2f} | {longest} |")  # fmt: skip
    print("\n| Another program, louder than the game by | Rule | Pieces | Right | Near | Wrong "
          "| Refused | of which the best place was right |")
    print("|---|---|---|---|---|---|---|---|")
    for (db, rule), seen in mixed.items():
        refused = seen["refused"] + seen["refused, though right"]
        print(f"| {db} dB | {rule} | {sum(seen.values())} | {seen['right']} | {seen['near']} "
              f"| {seen['WRONG']} | {refused} | {seen['refused, though right']} |")
    print("\n| Rule | Pieces matched against sound the game's is not in | Accepted "
          "| Highest score accepted |")
    print("|---|---|---|---|")
    for rule, (pieces, accepted, highest) in absent.items():
        print(f"| {rule} | {pieces} | {accepted} | {highest:.3f} |")
    print("\n| Rule, or length of piece | Pieces | Silent | Right | Near | Wrong | Refused |")
    print("|---|---|---|---|---|---|---|")
    for name, seen in totals.items():
        refused = seen["refused"] + seen["refused, though right"]
        print(f"| {name} | {sum(seen.values())} | {seen['silent']} | {seen['right']} "
              f"| {seen['near']} | {seen['WRONG']} | {refused} |")  # fmt: skip


if __name__ == "__main__":
    action, folder = sys.argv[1], Path(sys.argv[2])
    if folder.is_relative_to(HERE.parent.parent) or "onedrive" in str(folder).lower():
        raise SystemExit("OUT_DIR must be outside the repository and OneDrive")
    folder.mkdir(parents=True, exist_ok=True)
    if action == "capture":
        capture(folder, int(sys.argv[3]))
    else:
        {"record": record, "rehearse": rehearse, "analyse": analyse}[action](folder)
