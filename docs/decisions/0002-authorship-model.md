# 0002: The owner directs; Claude Code writes the code

- **Date:** 31 December 2026
- **Status:** Accepted

## Context

The original plan had the owner write the core of the pipeline herself (capture, onset detection, direction, audio features, classifier inference and urgency ranking), with Claude Code as tutor and reviewer. No core code had been written when this decision was made.

## Options considered

1. **Whole project:** Claude Code writes all code. The owner directs, decides the designs, studies the code and answers the defence questions.
2. **Phase 0 only:** Claude Code writes the throwaway capture check; the owner still writes the core from Phase 1.
3. **No change:** the owner writes the capture check and the core.

## Choice

Option 1.

## Reason

The owner's stated way of working: she does not write code; she gives the instructions, and keeps full control over, and understanding of, every line that is written.

## Consequences

- The core is recorded as AI-written. The repository cannot be used as evidence that the owner wrote it.
- The evidence of her skill is instead the design decisions, the measurements, the defence answers, the interview notes and the whiteboard checks. These matter more than before, so they are not optional.
- Every commit containing code carries a `Co-Authored-By` trailer.
- On 1 January 2027 the owner added that Claude Code also reviews, approves and merges the pull requests, and then shows her the code, the system design and the story. No second person checks a change before it is merged, so CI, measurements and the review notes in each pull request carry more weight.
- Authorship is recorded in `docs/AUTHORSHIP.md` and the commit trailers, not in the README.

## What would change it

The owner deciding to write a part herself, or a whiteboard check showing that studying the code is not enough for her to defend it.
