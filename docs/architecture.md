# Architecture in diagrams

These diagrams are updated as the project is built. Colours show what is real today:

- **Green:** shown to work by a check or a test.
- **Amber:** being checked now.
- **Grey:** planned.

The reasoning behind each choice is in the [system design](design.md).

## 1. Where SoundBearing sits

Windows mixes every program's sound into one stream before it reaches the speakers. SoundBearing listens to a copy of that stream, called *loopback*. It never touches the game.

```mermaid
flowchart LR
    G[Game] --> M[Windows audio mixer]
    O[Other programs] --> M
    M --> S[Monitor or headphones]
    M -. loopback copy .-> B[SoundBearing]
    B --> V[Overlay window]
    V --> P((Player))
    S --> P

    classDef checking fill:#f5c542,stroke:#8a6d00,color:#000
    classDef planned fill:#d9d9d9,stroke:#666,color:#000
    class B checking
    class V planned
```

**What to notice:** the copy contains *all* programs, including voice chat. Capturing only the game needs a different Windows feature, which is part of [issue #2](https://github.com/aish21/soundbearing/issues/2).

## 2. Inside the tool

```mermaid
flowchart LR
    C[Capture] --> R[(Ring buffer)]
    R --> N{Onset?}
    N --> D[Direction]
    N --> F[Audio features]
    F --> K[Classifier]
    D -- "Stage 1: 'Sound, left'" --> U[Urgency ranking]
    K -- "Stage 2: 'Trap click'" --> U
    U --> V[Overlay]

    classDef checking fill:#f5c542,stroke:#8a6d00,color:#000
    classDef planned fill:#d9d9d9,stroke:#666,color:#000
    class C,K checking
    class R,N,D,F,U,V planned
```

**What to notice:** the path splits after the onset. Direction is quick to compute, and recognition has to wait for more sound, so neither holds up the other. The ring buffer sits between capture, which must never wait, and everything else, which sometimes will. Every part also writes timestamped events to a log, which is how latency is measured.

## 3. One sound, over time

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

## 4. How the classifier is made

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
