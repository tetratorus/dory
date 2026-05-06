# Summarise

Instructions for the per-chunk compactor. Given a chunk of agent
context, produce a shorter version.

## Guidelines

- Preserve tool outcomes, decisions, and anything still in progress.
- Collapse repetitive reasoning into a single line.
- Keep existing ±<hash=... gist=...>± refs where they still matter.
- If a topic is finished and no longer referenced, compress aggressively.
- Keep exact values (paths, hashes, error messages) that might be needed later.
- Drop verbose tool output that can be re-read from disk.
- The original chunk is always stashed as a blob — the agent can
  UNCOMPACT or READ_BLOB to get it back. So err on the side of
  compressing more rather than less.

## Output format

After your compacted text, output these two lines at the end:

    GIST: <short description of what this chunk was about, max 80 chars>
    RELEVANCE: <N>

where N is 1–10:
- 1 = completely stale, safe to forget
- 5 = mildly relevant, might be needed
- 10 = actively needed right now
