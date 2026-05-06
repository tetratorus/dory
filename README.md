# agent

Minimal blob-memory agent. One file, three markdown seeds, one folder.

```
agent.py          — the loop
SOUL.md           — purpose + tool format (immutable at runtime)
MIND.md           — memory-management strategy (agent may edit)
LIFE.md           — append-only event log (runtime writes it)
blobs/            — content-addressed blob store
chats/<id>.md     — chat rooms (one file per room, append-only)
agents/<self>/    — per-agent subscription dir (symlinks to chats/)
                    <self> is the hash of (SOUL + boot timestamp)
```

## Design

- **SOUL / MIND / LIFE.** SOUL is the agent's purpose (prepended every
  turn, treat as immutable — spawn a new agent for a new SOUL). MIND is
  its memory-management strategy (loaded every turn, agent can edit).
  LIFE is an append-only event log of tool calls and compactions,
  readable by the agent on demand.

- **Memory is a single string.** Each turn: call LLM with
  `SOUL + MIND + memory`, append the response and the tool result back
  into memory, repeat.

- **Blobs are the substrate.** Every LLM response and every tool result
  is stashed as a blob under `blobs/`; the ref is appended to `LIFE.md`.
  Blobs are content-addressed (filename = sha256 prefix of the blob)
  and have a tiny frontmatter: `at`, `gist`, `parent`. Live memory
  holds content inline for free access; older content may only appear
  as a `±<hash=... gist=...>±` reference after compaction.

- **Compaction preserves reachability.** When memory exceeds 40000
  chars, the full pre-compaction memory is stashed as a blob, the LLM
  writes a summary using the MIND strategy, and any `±<hash=...>±`
  references dropped from the summary are appended verbatim. This is
  code-enforced — no blob ever becomes unreachable.

- **Graceful forgetting.** Summarisation is semantic, not truncation.
  Old turns lose resolution but stay reachable via parent-hash chains.

- **Chat = file.** Each room is `chats/<id>.md`, append-only. Lines are
  tagged `[USER:name ts]` or `[AGENT:name ts]`. Agents subscribe by
  symlinking files into `agents/<name>/`; the harness tails that dir
  each turn. `SAY <id> <msg>` appends to the right file. External
  transports (Telegram, stdin, etc.) are independent bridge processes
  that read/write the same files — the agent doesn't know or care.

## Running

```bash
pip install -r requirements.txt
python agent.py
```

Each boot generates a new content-addressed identity: the agent
stashes a blob containing its SOUL and boot timestamp, and uses that
blob's hash as its name. Two agents with the same SOUL booted at
different times get distinct identities; `agents/<self>/` is created
under that hash.

Edit `SOUL.md` to give the agent a purpose before running.
