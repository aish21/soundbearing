"""Phase 1: which way of scoring a match can be trusted, and what rule should accept an answer?

Throwaway. Every trial makes up a "game" sound, cuts one second from a known place, hides it
in the same sound with another program's sound on top, and asks each way of scoring where the
piece came from. An answer is accepted if it scores at least some least score and at least
twice the best score anywhere else. Accepted answers are counted as right (within 2 frames),
or badly wrong (more than 1 ms out).

Usage: python line_up_choice.py   (no sound; about 40 seconds)
"""

import numpy as np

from soundbearing.line_up import APART, CLEAR, PIECE, SEARCH, fit

RATE = 48_000
TRIALS = 40
rng = np.random.default_rng(7)


def noise(frames: int, bass: float) -> np.ndarray:
    """Noise whose power falls as 1 / pitch ** bass: 0 white, 1 pink (as most sound), 2 brown."""
    pitches = np.fft.rfft(rng.standard_normal(frames))
    pitch = np.fft.rfftfreq(frames, 1 / RATE)
    pitch[0] = pitch[1]
    return level(np.fft.irfft(pitches / pitch ** (bass / 2), frames))


def level(sound: np.ndarray) -> np.ndarray:
    return sound / max(np.sqrt(np.mean(sound**2)), 1e-9)


def below(frames: int, hz: float) -> np.ndarray:
    pitches = np.fft.rfft(rng.standard_normal(frames))
    pitches[np.fft.rfftfreq(frames, 1 / RATE) > hz] = 0
    return level(np.fft.irfft(pitches, frames))


def chord(frames: int) -> np.ndarray:
    """Four steady notes: sound that repeats."""
    seconds = np.arange(frames) / RATE
    notes = (220, 277.18, 329.63, 440)
    return level(sum(np.sin(2 * np.pi * hz * seconds + rng.uniform(0, 6)) for hz in notes))


def footsteps(frames: int) -> np.ndarray:
    """Short bursts of pink noise at irregular times, with silence between."""
    sound, at = np.zeros(frames), int(rng.integers(0, 8_000))
    while at < frames - 4_000:
        sound[at : at + 4_000] += noise(4_000, 1) * np.exp(-np.arange(4_000) / 700)
        at += int(rng.integers(14_000, 30_000))
    return level(sound)


GAMES = {
    "white noise": lambda n: noise(n, 0),
    "pink noise": lambda n: noise(n, 1),
    "brown noise": lambda n: noise(n, 2),
    "nothing above 500 Hz": lambda n: below(n, 500),
    "footsteps": footsteps,
    "chord": chord,
    "chord, and pink noise 20 dB quieter": lambda n: chord(n) + 0.1 * noise(n, 1),
}
OTHERS = {"pink noise": lambda n: noise(n, 1), "chord": chord, "footsteps": footsteps}


def scores(piece: np.ndarray, within: np.ndarray, way: str) -> tuple[int, float, float]:
    """Where the piece fits best, its score there, and the best score anywhere else."""
    if way == "differences":
        piece, within = np.diff(piece), np.diff(within)
    places = len(within) - len(piece) + 1
    size = 1 << (len(within) - 1).bit_length()
    cross = np.fft.rfft(within, size) * np.conj(np.fft.rfft(piece, size))
    if way == "phase transform":  # every pitch counts the same, however loud it is
        score = np.fft.irfft(cross / np.maximum(np.abs(cross), 1e-30), size)[:places]
    else:
        total = np.concatenate(([0.0], np.cumsum(within**2)))
        under = np.maximum(total[len(piece) :] - total[:places], 1e-30)
        score = np.fft.irfft(cross, size)[:places] / np.sqrt((piece @ piece) * under)
    best = int(score.argmax())
    top = float(score[best])
    score[max(0, best - APART) : best + APART + 1] = 0
    return best, top, float(score.max())


def trial(game_of, other_of, db: float | None) -> tuple[int, np.ndarray, np.ndarray]:
    """The true place, the piece as the game-only stream has it, and the whole PC's sound."""
    frames = PIECE + 2 * SEARCH
    true = int(rng.integers(0, 2 * SEARCH))
    game = game_of(frames)
    # The two copies of the game's sound differ a little, as two real streams might.
    within = game + 1e-4 * rng.standard_normal(frames)
    if other_of is not None:
        within = within + other_of(frames) * 10 ** (db / 20)
    return true, game[true : true + PIECE] + 1e-4 * rng.standard_normal(PIECE), within


def cases(levels: tuple):
    for game, game_of in GAMES.items():
        yield game, "nothing", None, game_of, None
        for other, other_of in OTHERS.items():
            for db in levels:
                yield game, other, db, game_of, other_of


def ways() -> None:
    least = {"the sound itself": 0.1, "differences": 0.1, "phase transform": 0.05}
    total = {way: [0, 0, 0] for way in least}
    for _game, _other, db, game_of, other_of in cases((0, 15)):
        for _ in range(TRIALS):
            true, piece, within = trial(game_of, other_of, db)
            for way, enough in least.items():
                place, top, next_best = scores(piece, within, way)
                if top >= enough and top >= CLEAR * next_best:
                    total[way][0] += abs(place - true) <= 2
                    total[way][1] += abs(place - true) > APART
                    total[way][2] = max(total[way][2], abs(place - true))
    trials = TRIALS * len(list(cases((0, 15))))
    print(f"| Matching on | Accepted and right, of {trials:,} | Accepted and more than 1 ms out "
          "| Worst accepted answer, frames out |")  # fmt: skip
    print("|---|---|---|---|")
    for way, (right, wrong, worst) in total.items():
        print(f"| {way.capitalize()} | {right:,} | {wrong} | {worst:,} |")


def least_scores() -> None:
    """The rule as built, with other least scores. Shows the rows where the least score matters."""
    tried = (0.0, 0.05, 0.1, 0.2)
    total = {enough: [0, 0] for enough in tried}
    print("\n| Game | Other program | Louder than the game by, dB | "
          + " | ".join(f"Least score {enough or 'none'}" for enough in tried) + " |")  # fmt: skip
    print("|---|---|---|" + "---|" * len(tried))
    for game, other, db, game_of, other_of in cases((0, 10, 20, 30)):
        right = {enough: 0 for enough in tried}
        for _ in range(TRIALS):
            true, piece, within = trial(game_of, other_of, db)
            found = fit(piece, within)
            for enough in tried:
                if found and found.score >= enough and found.score >= CLEAR * found.next_best:
                    right[enough] += abs(found.place - true) <= APART
                    total[enough][0] += abs(found.place - true) <= APART
                    total[enough][1] += abs(found.place - true) > APART
        if len(set(right.values())) > 1:
            print(f"| {game} | {other} | {db} | " + " | ".join(map(str, right.values())) + " |")
    trials = TRIALS * len(list(cases((0, 10, 20, 30))))
    print(f"\nOf {trials:,} trials, 40 in each row. Rows where every least score gave the same "
          "count are left out.")  # fmt: skip
    for enough, (right, wrong) in total.items():
        print(f"Least score {enough or 'none'}: accepted and within 1 ms {right:,}, "
              f"accepted and more than 1 ms out {wrong}")  # fmt: skip


if __name__ == "__main__":
    ways()
    least_scores()
