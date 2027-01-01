# What does recording an event cost the stage that sends it?

- **Date:** 1 January 2027
- **Commit:** `7e57428`
- **Hardware:** Ryzen 5 7600 (6 cores), 32 GB RAM, Windows 11 build 26300, NVMe SSD. Background load was not recorded.
- **Used by:** [decision 0010](../decisions/0010-event-log.md)

## Answer

Writing straight to the file usually takes a few microseconds, but its worst case was up to 6 ms. Handing the event to a queue never took more than 0.07 ms. The finished log, which makes the line of text and then hands it over, takes about 2.4 microseconds, with a worst case of 0.6 ms.

## Measurements

20,000 events for each row, sent back to back, timed in the thread that sends them. Microseconds; each cell gives the range over the runs.

| Way | Runs | Median | 99th percentile | Worst |
|---|---|---|---|---|
| Write to the file and flush, every event | 4 | 4.6 to 7.1 | 10 to 33 | 528 to 2,054 |
| Write to the file, flush when Python chooses | 4 | 2.4 to 3.9 | 7 to 22 | 75 to 6,084 |
| Hand to a queue; another thread writes | 4 | 0.1 | 0.2 | 10 to 69 |
| The finished log: make the line, then hand it to a queue | 2 | 2.3 to 2.4 | 4.2 to 5.0 | 181 to 617 |

- **The finished log costs more than the bare queue** because it turns the event into text before handing it over. That is deliberate: a value that cannot be written then fails in the stage that sent it.
- **Its worst case is probably the two threads taking turns,** with 20,000 events arriving at once. This was not confirmed. In use, events come a few times a second.
- **All 20,000 events were in the file afterwards,** in every run.

## Method

```powershell
$py = "$env:USERPROFILE\anaconda3\envs\soundbearing-spikes\python.exe"
& $py spikes/event_log.py
```

The files are written under `%LOCALAPPDATA%`, outside OneDrive, and deleted afterwards. The first two runs were made just before a change to the script's layout, and the third before the last row was added.

## Limitations

- **A quiet disk.** A busy one, or a virus scan, could make a direct write far slower than anything seen here. That risk, not these numbers, is the main reason for the queue.
- **One fast SSD.** A hard disk was not tried.
