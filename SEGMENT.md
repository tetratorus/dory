# Segment

Instructions for the context chunker. Given numbered context lines,
identify conceptual chunks — logical units of work.

## What is a chunk

A chunk is a contiguous sequence of lines that belong to one logical
activity. Examples:

- Reading a file (possibly across several tool calls if there were errors)
- A debugging session for one specific bug
- A conversation topic or task discussion
- A sequence of tool calls exploring one question
- Boot/setup lines

## Guidelines

- Chunks must not overlap.
- Every line should belong to at most one chunk.
- Prefer larger chunks over many tiny ones — group related tool calls
  together even if they span many lines.
- A single tool call and its result usually belong to the same chunk as
  the reasoning that preceded it.
- Existing blob refs (±<hash=... gist=...>±) that sit on their own line
  are already compacted — they can be a chunk of one line, or grouped
  with adjacent context.
