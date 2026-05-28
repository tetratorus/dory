# Dory

<p align="center"><img src="dory.png" width="120"></p>

Minimal agent with forgetting (~330 lines).

> Agents today are bad at forgetting, and worse at
> remembering that they forgot. Forgetting is a *good* thing actually.
> Evolution didn't select for photographic memory in humans for a
> reason: when you're planning a
> trip to Japan and you're picking a seat on the flight, you don't
> need sushi restaurants in your head — and later, when you're
> planning meals, you can rehydrate that context on demand. Dory does
> the same: old context gets compacted — details fade but the gist
> remains, and the original is always one UNCOMPACT away.

```
agent.py             — the loop
SOUL.md              — purpose + tool format (immutable)
blobs/               — content-addressed blob store (shared)
chats/<id>.md        — chat rooms (one file per room, append-only)
agents/<self>/       — per-identity dir; <self> = hash(SOUL + boot ts)
  ├ LIFE.md          — append-only event log (every turn, every tool)
  ├ MEMORY.md        — agent-editable working notes (capped at 10000ch)
  ├ context.md       — last live context (resume point)
  └ subs/            — chat subscriptions (symlinks into chats/)
```

## Design

- **SOUL / LIFE / MEMORY.** SOUL is the agent's purpose (immutable).
  LIFE is the append-only event log, per-identity; the last 50 lines
  are injected each turn. MEMORY is the agent's own scratchpad —
  learned preferences and notes it edits with `EDIT_FILE`.

- **Prompt order.** Each turn: `SOUL + harness + MEMORY + context + LIFE`.
  Stable prefix first, append-only context next, volatile tail last —
  optimised for LLM prompt caching.

- **Blobs are the substrate.** Every LLM response and every tool result
  is stashed as a blob under `blobs/`; the ref is appended to `LIFE.md`.
  Blobs are content-addressed (filename = sha256 prefix of the blob)
  and have a tiny frontmatter: `at`, `gist`, `parent`. Live memory
  holds content inline for free access; older content may only appear
  as a `◱hash=... gist=...◲` reference after compaction.

- **Halving compaction.** When context exceeds the limit, the first
  half of context (by line count) is dumped to a blob and replaced
  with a single ref. No LLM call, no chunking, no relevance scoring —
  just a clean fold. The agent can `UNCOMPACT` the ref to pull the
  original back inline, or `READ_BLOB` to peek without rehydrating.
  Repeat halvings produce a chain of refs that always reach the
  original content one step at a time.

- **Graceful forgetting.** Old context lives on as a blob ref with a
  short gist. The agent can `UNCOMPACT` any ref to restore it.

- **Chat = file.** Each room is `chats/<id>.md`, append-only. Lines are
  tagged `[USER:name ts]` or `[AGENT:name ts]`. Agents subscribe by
  symlinking files into `agents/<name>/`; the harness tails that dir
  each turn. `SAY <id> <msg>` appends to the right file. External
  transports (Telegram, stdin, etc.) are independent bridge processes
  that read/write the same files — the agent doesn't know or care.

## Running

```bash
pip install -r requirements.txt
export DEEPSEEK_API_KEY=...
python agent.py            # fresh boot: new identity
python agent.py <hash>     # resume an existing agent by its <self> hash
```

Defaults to `deepseek-v4-pro` via `api.deepseek.com`. Reasoning
content is captured and prepended to context inside `<reasoning>` tags.
Pass `--verbose` to print LIFE events to stdout.

Each fresh boot generates a new content-addressed identity: the agent
stashes a blob of its SOUL plus boot timestamp, and uses that hash as
its name. Two agents with the same SOUL booted at different times get
distinct identities; their state lives under `agents/<self>/`.

Edit `SOUL.md` to give the agent a purpose before running. Talk to a
running agent with `python chat.py [room_id]` (defaults to room
`dev`). Wipe runtime state with `python clean.py`.
