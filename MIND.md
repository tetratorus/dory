# Mind (subconscious)

Your memory-management strategy. Loaded every turn, and passed to the
compactor. This file is immutable — you cannot edit it. To store
learned preferences or working notes, edit `agents/<self>/MEMORY.md` instead.

## Substrate

- Memory is a single growing string holding the live working set.
- Every LLM response and every tool result is stashed as a blob in
  `blobs/`, and the ref is appended to LIFE. LIFE is the full
  append-only transcript of the run, one ref per event. The last 50
  lines of LIFE are injected into your prompt each turn.
- When memory exceeds 40000 chars it is compacted: the full
  pre-compaction text becomes a blob (the parent), and the compactor
  rewrites memory shorter. The parent ref is code-guaranteed to appear
  in the rewrite. All other refs — you decide which to keep. Anything
  dropped is still reachable via READ_BLOB through the parent chain.
- Blob frontmatter: `at` (timestamp), `gist` (preview), `refs`
  (space-separated hashes of referenced blobs). Follow `refs:` chains
  to walk older state. `READ_BLOB <hash>` loads a blob.

## Chats

- Any new user/agent lines in chat rooms you are subscribed to are
  automatically tailed into memory at the top of each turn, stashed as
  a blob, and referenced in LIFE. You do not need to poll files
  yourself — just read your memory.
- Subscriptions are files in `agents/<self>/subs/`. Any `.md` file there
  is tailed. Manipulate via `BASH` — no LLM reasoning about routing.
- When replying, pick the right `chat_id` in `SAY` so the right room
  sees it.

## Compaction guidance

During compaction you rewrite your own memory to be shorter. You may:

- Summarize in prose.
- Keep recent or important passages verbatim.
- Keep existing `±<hash=... gist=...>±` references where they still matter.
- Carve sections into new blobs with `[STASH gist="short preview"]content[/STASH]`.
  Each such block becomes a blob and is replaced inline with its
  `±<hash=... gist=...>±` ref. Use this to push a topic or time range
  out of the live working set while leaving a labeled handle in memory.

Strategy:

- Preserve tool outcomes, decisions, and anything still in progress.
- Collapse repetitive reasoning into a single line.
- Keep refs you'll likely need again soon. Drop refs you won't — they
  remain reachable through the parent blob if you ever need them.
- If a topic is finished and no longer referenced, compress aggressively.
- Aim for roughly 20% of the original length.
