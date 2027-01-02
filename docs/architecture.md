# Architecture in diagrams

These diagrams are updated as the project is built. Colours show what is real today:

- **Green:** a check showed that it can work. The finished part may not exist yet.
- **Grey:** planned.

The reasoning behind each choice is in the [system design](design.md).

## 1. Where SoundBearing sits

Windows mixes every program's sound into one stream before it reaches the speakers. SoundBearing listens to a copy of the sound, called *loopback*. It never touches the game. There are two places to take the copy from.

```mermaid
flowchart LR
    G[Game] --> M[Windows audio mixer]
    O[Other programs] --> M
    M --> S[Monitor or headphones]
    M -. "everything, about 20 ms" .-> B[SoundBearing capture]
    B -. "silence, so the mixer never stops" .-> M
    G -. "game only, about 55 ms" .-> B
    B --> V[Overlay window]
    V --> P((Player))
    S --> P

    classDef done fill:#7bc47f,stroke:#2d6a31,color:#000
    class B,V done
```

**What to notice:** the fast copy contains *all* programs, including voice chat. The clean copy contains only the game, but arrives too late for the 50 ms target. Both were [measured](results/phase-1-capture-latency.md), through the finished pipeline. SoundBearing will use both: the fast one for the direction, the clean one for the name ([decision 0005](decisions/0005-capture-the-pc-and-the-game.md)).

**The gap between the two is not fixed.** Each listener gets a delay of its own when it starts, and virtual surround such as Windows Sonic [adds 40 to 50 ms to the fast copy alone](results/phase-1-game-stream.md), so that the clean copy arrives first. The two are lined up by matching their sound: see diagram 6.

**One output at a time.** The mixer in the picture belongs to one output. A game that moves to a headset is mixed there, and the copy from the monitor goes quiet. So the tool follows the game: see diagram 9.

**Why it plays silence:** when no program is playing, the mixer stops and the copy stops with it. Then the count of frames would fall behind the clock. A stream of silence [keeps it running](results/phase-1-silent-stream.md) and adds nothing to the sound.

## 2. Inside the tool

```mermaid
flowchart LR
    C1[Capture: whole PC] --> R1[(Ring buffer)]
    C2[Capture: game only] --> R2[(Ring buffer)]
    R1 --> A[Line the two up]
    R2 --> A
    A -. "how far apart" .-> F
    R1 --> N{Onset?}
    N --> D[Direction]
    N -- "what to look for" --> F[Audio features]
    R2 --> F
    F --> K[Classifier]
    D -- "Stage 1: 'Sound, left'" --> U[Urgency ranking]
    K -- "Stage 2: 'Trap click'" --> U
    U --> V[Overlay]
    C1 -. events .-> L[(Event log)]

    classDef done fill:#7bc47f,stroke:#2d6a31,color:#000
    classDef planned fill:#d9d9d9,stroke:#666,color:#000
    class C1,C2,R1,R2,A,K,D,V,L done
    class N,F,U planned
```

**What to notice:** the path splits after the onset. Direction is quick to compute, and recognition has to wait for more sound, so neither holds up the other. Each stage listens to the stream that suits its time limit. If a sound never turns up in the game-only stream, it came from another program, and its indicator is withdrawn. The ring buffers sit between capture, which must never wait, and everything else, which sometimes will ([decision 0008](decisions/0008-ring-buffer.md)). Every part also writes timestamped events to a log, which is how latency is measured. So far capture and lining up do: see diagram 7.

**What "direction" can know:** on two channels, left or right, but not ahead or behind. See diagram 10.

## 3. Inside the ring buffer

A ring of four blocks, just after block 5 arrived. The real one holds 200 blocks of 10 ms, which is 2 seconds.

```mermaid
flowchart LR
    C[Capture] -- "block 5" --> S1
    subgraph ring [Ring buffer]
        S0["Slot 0: block 4"]
        S1["Slot 1: block 5, newest"]
        S2["Slot 2: block 2, oldest"]
        S3["Slot 3: block 3"]
    end
    S1 --> A["Fast reader: wants block 5"]
    S2 --> B["Slow reader: wants block 1, gets block 2 and is told that 1 block was lost"]
    OLD["Block 1: has left the ring"] -.-> D["A reader that picked up block 1 earlier still has it intact"]

    classDef done fill:#7bc47f,stroke:#2d6a31,color:#000
    class C,S0,S1,S2,S3,A,B,D done
```

**What to notice:** block 5 went into slot 1 because 5 divided by 4 leaves 1. It took the *place* of block 1 but did not change it. Blocks are never altered, so a reader can never receive half of one sound and half of another. The code is in [ring_buffer.py](../src/soundbearing/ring_buffer.py).

## 4. How capture notices lost sound

The capture library gives no warning when sound goes missing, so capture checks for itself ([decision 0009](decisions/0009-whole-pc-capture.md)).

```mermaid
flowchart LR
    A[A block arrives] --> B[Store it in the ring]
    B --> C["How late is it, going by the count of frames?"]
    C --> D{"Half a second of blocks seen?"}
    D -- "not yet" --> A
    D -- yes --> E{"Is even the least late block a block or more behind?"}
    E -- "no: sound was only late" --> F["Follow the slow drift between the two clocks, and say in the log when frame 0 arrived"]
    E -- "yes: sound was lost" --> G[Put silence in the ring and record the gap]

    classDef done fill:#7bc47f,stroke:#2d6a31,color:#000
    class A,B,C,D,E,F,G done
```

**What to notice:** storing comes first, so nothing delays it. Late sound catches up and lost sound never does, which is why the check waits half a second before deciding. Its totals [agreed with the truth](results/phase-1-lost-sound.md) to within 1 to 2 ms for each gap. The code is in [capture.py](../src/soundbearing/capture.py).

## 5. How the game is heard alone

Windows will hand over the sound of one program, a packet of 10 ms at a time ([decision 0012](decisions/0012-game-only-stream.md)). A packet is *checked out*, copied, and handed back.

```mermaid
flowchart LR
    W["Wait for a packet, or for the game to exit"] -- packet --> T[Check it out from Windows]
    T --> C[Copy it]
    C --> H[Hand it back at once]
    H --> Q{"Was it checked out for more than 150 ms?"}
    Q -- no --> P["Pass it on as a block, with its arrival time"]
    P --> W
    Q -- "yes: the stream is spoiled" --> N[Throw the stream away and open a fresh one]
    N --> W
    W -- "the game has exited" --> E[Stop, and say so]

    classDef done fill:#7bc47f,stroke:#2d6a31,color:#000
    class W,T,C,H,Q,P,N,E done
```

**What to notice:** the packet is handed back before anything else is done with it, because where a hold-up lands [decides what Windows does](results/phase-1-game-stream.md):

| The reader is held up | What Windows does | How it is noticed |
|---|---|---|
| Between packets, for more than about 35 ms | Drops the sound it had no room for. Fewer frames arrive | By the check in diagram 4, exactly as for the whole PC |
| With a packet checked out, for up to 150 ms | Nothing is lost | |
| With a packet checked out, for 300 ms | Sends fragments and silence, and then runs up to 90 ms late | The reader times each packet, and opens a fresh stream. The frames that never came are then found by the check in diagram 4 |

Windows sends zeros while the game is quiet, so this stream needs no silence played for it. The code is in [game_source.py](../src/soundbearing/game_source.py).

## 6. How the two streams are lined up

The same sound has one frame number in the whole-PC stream and another in the game-only stream, and the difference is new on every start. It is found by matching the sound ([decision 0012](decisions/0012-game-only-stream.md)).

```mermaid
flowchart LR
    P["Take one second of the game-only stream"] --> S["Slide it along the whole-PC stream, 100 ms either side of where the arrival times suggest"]
    S --> Q{"Does one place score at least 0.1, and twice as much as any other?"}
    Q -- yes --> Y["Lined up: the offset is known to the frame"]
    Q -- "no: silence, or sound that repeats" --> K[Keep the last answer]
    K -- "1 second later" --> P
    Y -- "10 seconds later, as a check" --> P
    G([Sound is lost from either stream]) --> D["In doubt: use only sound from after the loss"]
    D --> P

    classDef done fill:#7bc47f,stroke:#2d6a31,color:#000
    class P,S,Q,Y,K,G,D done
```

**What to notice:** the answer is only trusted when nowhere else comes close. A steady note fits equally well one wavelength along, so it is refused, and the last answer is kept. What is matched is the *change* from each sample to the next. Most sound is mostly bass, which changes slowly and fits nearly as well a little to either side; the changes leave that out, and the right place stands out sharply.

On a live hiss this was [exact to the frame in 12 matches out of 12](results/phase-1-lining-up.md), 1.13 seconds after the game's first sound. In seven and a half minutes of Skyrim it was never wrong, and refused 3 seconds in 304, all of them menu music. After the whole PC lost sound, the streams came back 2 ms further apart, because capture reports a loss to the nearest block: that is why the match is made again. The check every 10 seconds is there for a loss too small for capture to notice. One match costs about 3 ms, and capture waits for it, so the slow first one is made before any sound arrives. The code is in [line_up.py](../src/soundbearing/line_up.py).

## 7. How an event is recorded

An event is one line of text in a file ([decision 0010](decisions/0010-event-log.md)):

```json
{"kind": "timed", "frame": 24480, "clock": 100.513, "data": {"stream": "pc", "frame_zero": 100.0}}
{"kind": "gap", "frame": 96000, "clock": 102.013, "data": {"stream": "pc", "frames": 1440}}
```

```mermaid
flowchart LR
    S["A stage: capture and lining up today, onset and label later"] -- "makes one line of text" --> Q[(Queue)]
    Q --> W[Writer thread]
    W --> F[("File: one event to a line")]
    F --> T["Latency: clock, minus when that frame arrived"]
    F --> R["Replay check: everything but clock must match"]

    classDef done fill:#7bc47f,stroke:#2d6a31,color:#000
    class S,Q,W,F,T,R done
```

**What to notice:** an event carries two times. `frame` says where in the sound it happened, and is the same when a recording is replayed. `clock` says when the tool knew, and is different on every run. The stage only puts a line in a queue, which [takes about 2.4 microseconds](results/phase-1-event-log.md); waiting for the disk is another thread's job. The code is in [events.py](../src/soundbearing/events.py).

**How latency is read.** Twice a second each stream says when its frame 0 arrived, as a `timed` event. Frame 96,000 is two seconds of sound later, so above it arrived at 100.0 + 2 = 102.0 s. The event about it was sent at 102.013 s: 13 ms after its sound. [latency.py](../src/soundbearing/latency.py) does this for a whole log, and the figures are [good to about half a millisecond](results/phase-1-capture-latency.md#delays-read-from-the-log).

## 8. Live or replayed

A recording holds every block exactly as it arrived, with its arrival time and the stream it came from ([decision 0011](decisions/0011-recording-and-replay.md)).

```mermaid
flowchart LR
    W[Whole-PC source] --> B{{"One block at a time: its stream, its sound, its arrival time"}}
    G[Game-only source] --> B
    F[(Recording)] -- replay --> B
    B -. "live only" .-> S[Recorder]
    S --> F
    B --> C1["Capture, whole PC: number frames, notice lost sound"]
    B --> C2["Capture, game only: the same"]
    C1 --> R1[(Ring buffer)]
    C2 --> R2[(Ring buffer)]
    R1 --> M["Line the two up"]
    R2 --> M
    C1 -. events .-> L[(Event log)]
    C2 -. events .-> L
    M -. events .-> L

    classDef done fill:#7bc47f,stroke:#2d6a31,color:#000
    class W,G,B,F,C1,C2,R1,R2,M,L,S done
```

**What to notice:** everything to the right of the middle box is the same code in both cases, and cannot tell which it is listening to. Live, the two sources run on two threads, and a replay has only one. So the middle box lets one block through at a time, and writes it to the recording before it is handled: the order in the file is then the order things happened in. Lining the streams up reads both rings, so it is done in a block's turn too. A live session of 30 seconds with both streams, and sound really lost three times, [replayed with identical sound and events](results/phase-1-replay.md), in under 0.1 seconds. This is what lets every later stage be tested on real sessions after each change. The code is in [pipeline.py](../src/soundbearing/pipeline.py) and [recording.py](../src/soundbearing/recording.py).

## 9. Which output is listened to

The whole-PC stream is one output's sound. Once a second the tool asks Windows where the game is playing ([decision 0013](decisions/0013-output-changes.md)).

```mermaid
flowchart LR
    A["Once a second: ask Windows which outputs the game is playing on"] --> B{"Is one of them the output being listened to?"}
    B -- yes --> S[Stay]
    B -- no --> C{"Is it playing anywhere?"}
    C -- yes --> M["Go there"]
    C -- "no: paused, or not started" --> D{"Is the output being listened to still plugged in?"}
    D -- yes --> S
    D -- no --> F["Go to the Windows default"]
    M --> G{"2 channels at 48 kHz?"}
    F --> G
    G -- yes --> H["Close the capture and open it again on that output"]
    G -- no --> N["Listen to nothing, and say why"]
    H -. "no blocks for a tenth of a second" .-> L["Found as lost sound (diagram 4), and the streams are lined up again (diagram 6)"]

    classDef done fill:#7bc47f,stroke:#2d6a31,color:#000
    class A,B,S,C,M,D,F,G,H,N,L done
```

**What to notice:** the game decides, and the Windows default does not. Plugging in a headset changes the default, but a game may go on playing where it was, and then the tool must stay too. Nothing new was built for the moment of the move: the blocks that never came are found by the check that was already there. When the game moved, the tool [missed 0.56 and 0.73 seconds of its sound](results/phase-1-device-changes.md#the-tool-as-built) where it used to miss all of it, and the streams were lined up again 2.4 to 2.6 seconds after the move. Asking costs 3.2 ms and 0.15% of one processor core. The game-only stream needs none of this, because Windows delivers a program's sound wherever it is played. The code is in [outputs.py](../src/soundbearing/outputs.py) and [capture.py](../src/soundbearing/capture.py).

## 10. What two channels reveal

Skyrim places a sound by turning the left and right channels up or down ([measured](results/phase-0-skyrim-session.md)). Each box is what reaches the tool.

```mermaid
flowchart LR
    A["Sound ahead"] --> E["Both channels equal"]
    B["Sound behind"] --> E
    L["Sound on the left"] --> LL["Left channel louder"]
    R["Sound on the right"] --> RR["Right channel louder"]
    E --> Q["Ahead or behind: cannot tell"]
    LL --> OL["Left: certain"]
    RR --> OR["Right: certain"]

    classDef done fill:#7bc47f,stroke:#2d6a31,color:#000
    classDef lost fill:#e08a7d,stroke:#8a2d1f,color:#000
    class LL,RR,OL,OR done
    class E,Q lost
```

**What to notice:** two different situations lead to the same box. Once that has happened, no later step can separate them again, however clever it is. Red marks information that is lost before it reaches the tool. Virtual surround [recovers part of it](results/phase-0-virtual-surround.md), at a price.

## 11. One sound, over time

```mermaid
sequenceDiagram
    participant W as Windows
    participant C as Capture
    participant D as Direction
    participant K as Classifier
    participant V as Overlay
    W->>C: small blocks of sound, continuously
    Note over C: onset detected
    C->>D: first few milliseconds
    D->>V: "Sound, left" (target 50 ms)
    Note over C: more of the sound arrives
    C->>K: a longer window
    K->>V: "Trap click, left" (target 300 ms)
```

**What to notice:** most of the 300 ms is spent *waiting for sound to happen*, not computing. A faster model cannot remove that wait.

## 12. How the classifier is made

This runs once, on the developer's machine. Only the last box is shipped.

```mermaid
flowchart LR
    A[Game archives] --> X[Extract]
    X --> Y[Clean and label]
    Y --> Z[Split by recording]
    Z --> T[Training variations]
    Z --> H[Held-out tests]
    T --> M1[A: fixed model + small layer]
    T --> M2[B: fine-tuned model]
    T --> M3[C: trained from scratch]
    M1 & M2 & M3 --> J{Compare}
    H --> J
    J --> Q[Optimise] --> O[ONNX model]

    classDef done fill:#7bc47f,stroke:#2d6a31,color:#000
    classDef planned fill:#d9d9d9,stroke:#666,color:#000
    class X done
    class Y,Z,T,H,M1,M2,M3,J,Q,O planned
```

**What to notice:** the split happens *before* the variations are made. Done the other way round, near-copies of the same recording would land in both training and test data, and the score would be meaningless.
