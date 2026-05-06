#!/usr/bin/env python3
"""Minimal blob-memory agent. See README.md for design."""
import os, re, sys, time, base64, hashlib, mimetypes, subprocess, litellm

MODEL = "openai/deepseek-v4-pro"
API_BASE = "http://localhost:8183/deepseek/v1"
BLOB_DIR = "blobs"
CHATS_DIR = "chats"
CONTEXT_LIMIT = 160000  # ~40k tokens at 4 chars/token
RESULT_STASH_LIMIT = 2000
BASH_TIMEOUT = 60
LIFE_TAIL = 50
AGENTS_DIR = "agents"
MEMORY_LIMIT = 4000

REF_RE = re.compile(r'±<hash=(\w+) gist=[^>]*?(?: mime=([^ >]+))?>±')
FULL_REF_RE = re.compile(r'±<hash=\w+ gist=[^>]*>±')
TOOL_RE = re.compile(r'<TOOL: (\w+)>(.*?)</TOOL>', re.DOTALL)
STASH_RE = re.compile(r'\[STASH gist="([^"]*)"\](.*?)\[/STASH\]', re.DOTALL)

os.makedirs(BLOB_DIR, exist_ok=True)
os.makedirs(CHATS_DIR, exist_ok=True)
os.makedirs(AGENTS_DIR, exist_ok=True)

SELF = None      # agent identity — hash of (SOUL + boot timestamp), set in main()
SELF_DIR = None  # agents/<SELF>/
LIFE_PATH = None # agents/<SELF>/LIFE.md
MEMORY_PATH = None   # agents/<SELF>/MEMORY.md (per-agent working memory)
tail_offsets = {}  # chat_id -> last byte offset read


def now():
    return time.strftime("%Y%m%dT%H%M%S")


def life(event):
    with open(LIFE_PATH, "a") as f:
        f.write(f"[{now()}] {event}\n")


def stash(content, gist="", refs=(), mime="text/plain"):
    if isinstance(content, bytes):
        content = base64.b64encode(content).decode()
    refs_line = " ".join(refs)
    body = f"---\nat: {now()}\ngist: {gist}\nrefs: {refs_line}\nmime: {mime}\n---\n{content}"
    h = hashlib.sha256(body.encode()).hexdigest()[:12]
    open(f"{BLOB_DIR}/{h}", "w").write(body)
    safe = gist.replace("\n", " ").replace(">", "").replace("±", "")[:80]
    mime_tag = "" if mime == "text/plain" else f" mime={mime}"
    return h, f"±<hash={h} gist={safe}{mime_tag}>±"


def blob_body(h):
    text = open(f"{BLOB_DIR}/{h}").read()
    return text.split("\n---\n", 1)[1] if "\n---\n" in text else text


def parse_multimodal(prompt):
    """Split prompt into LLM content parts; image refs become image_url parts."""
    parts, last = [], 0
    for m in REF_RE.finditer(prompt):
        mime = m.group(2)
        if mime and mime.startswith("image/"):
            if prompt[last:m.start()]:
                parts.append({"type": "text", "text": prompt[last:m.start()]})
            parts.append({
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{blob_body(m.group(1))}"},
            })
            last = m.end()
    if not parts:
        return prompt
    if prompt[last:]:
        parts.append({"type": "text", "text": prompt[last:]})
    return parts


def llm(prompt):
    msg = litellm.completion(
        model=MODEL,
        api_base=API_BASE,
        api_key=os.environ["DEEPSEEK_API_KEY"],
        messages=[{"role": "user", "content": parse_multimodal(prompt)}],
    ).choices[0].message
    reasoning = getattr(msg, "reasoning_content", None) or ""
    return f"<reasoning>\n{reasoning}\n</reasoning>\n{msg.content}" if reasoning else msg.content


def compact(text, gist):
    parent_h, parent_ref = stash(text, gist=f"{gist} (pre-compact)")
    soul = open("SOUL.md").read()
    mind = open("MIND.md").read()
    memory = open(MEMORY_PATH).read()[:MEMORY_LIMIT]
    rewrite = llm(
        f"{mind}\n\n{memory}\n\n"
        f"Agent purpose:\n{soul}\n\n"
        "Rewrite the context below to be shorter. You may:\n"
        "  - summarize in prose,\n"
        "  - keep passages verbatim,\n"
        "  - keep existing ±<hash=... gist=...>± refs where they still matter,\n"
        '  - carve sections into new blobs with [STASH gist="short preview"]content[/STASH];\n'
        "    each such block is replaced by its ±<hash=... gist=...>± ref.\n"
        f"The full pre-compaction text is already stashed as {parent_ref}.\n\n"
        f"{text}"
    )
    rewrite = STASH_RE.sub(lambda m: stash(m.group(2).strip(), gist=m.group(1))[1], rewrite)
    if parent_ref not in rewrite:
        rewrite = f"{parent_ref}\n{rewrite}"
    life(f"compact parent={parent_h} {len(text)}ch->{len(rewrite)}ch")
    return rewrite


def _read_lines(path, rest):
    content = open(path).read()
    lines = content.splitlines()
    parts = rest.split() if rest else []
    offset = int(parts[0]) if len(parts) > 0 else 0
    limit = int(parts[1]) if len(parts) > 1 else len(lines)
    selected = lines[offset:offset + limit]
    if len(selected) < len(lines):
        selected.append(f"... ({len(lines)} lines total, showing {offset}:{offset + limit})")
    return "\n".join(selected)


def life_tail():
    try:
        lines = open(LIFE_PATH).read().splitlines()
        return "\n".join(lines[-LIFE_TAIL:])
    except FileNotFoundError:
        return ""


def last_turn_number():
    try:
        text = open(LIFE_PATH).read()
        matches = re.findall(r'turn (\d+)', text)
        return max(int(m) for m in matches) if matches else 0
    except FileNotFoundError:
        return 0


def run_tool(name, args):
    a = args.strip()
    if name == "READ_BLOB":
        m = REF_RE.search(a)
        if m:
            h = m.group(1)
            rest = a[m.end():].strip()
        else:
            parts = a.split()
            h, rest = parts[0], " ".join(parts[1:])
        return _read_lines(f"{BLOB_DIR}/{h}", rest)
    if name == "READ_FILE":
        parts = a.split()
        path, rest = parts[0], " ".join(parts[1:])
        return _read_lines(path, rest)
    if name == "READ_IMAGE":
        path = a.strip()
        mime, _ = mimetypes.guess_type(path)
        if not mime or not mime.startswith("image/"):
            return f"error: {path} is not a recognized image type (got mime={mime})"
        with open(path, "rb") as f:
            data = f.read()
        _, ref = stash(data, gist=f"image {os.path.basename(path)}, {len(data)} bytes", mime=mime)
        return ref
    if name == "WRITE_FILE":
        path, _, content = a.partition("\n")
        if path.strip() in ("SOUL.md", "MIND.md"):
            return f"error: {path.strip()} is immutable"
        open(path.strip(), "w").write(content)
        return f"wrote {path.strip()} ({len(content)} chars)"
    if name == "EDIT_FILE":
        parts = a.split("\n<<<\n", 2)
        if len(parts) != 3:
            return "error: EDIT_FILE expects 'path\\n<<<\\nOLD\\n<<<\\nNEW'"
        path, old, new = parts[0].strip(), parts[1], parts[2]
        if path in ("SOUL.md", "MIND.md"):
            return f"error: {path} is immutable"
        text = open(path).read()
        if text.count(old) != 1:
            return f"error: OLD must appear exactly once in {path} (found {text.count(old)})"
        open(path, "w").write(text.replace(old, new))
        return f"edited {path}"
    if name == "LIST":
        return "\n".join(sorted(os.listdir(a or ".")))
    if name == "BASH":
        p = subprocess.run(a, shell=True, capture_output=True, text=True, timeout=BASH_TIMEOUT)
        return (p.stdout + p.stderr) or f"(exit {p.returncode}, no output)"
    if name == "SAY":
        parts = a.split(None, 1)
        if len(parts) != 2:
            return "error: SAY expects '<chat_id> <message>'"
        chat_id, msg = parts
        path = f"{CHATS_DIR}/{chat_id}.md"
        with open(path, "a") as f:
            f.write(f"[AGENT:{SELF} {now()}] {msg}\n")
        return f"sent to {chat_id}"
    if name == "COMPACT":
        return "__COMPACT__"
    return f"unknown tool: {name}"


def tail_chats():
    """Read new bytes from all subscribed chats, strip own lines, return tagged content."""
    blocks = []
    own_prefix = f"[AGENT:{SELF} "
    subs_dir = f"{SELF_DIR}/subs"
    if not os.path.isdir(subs_dir):
        return ""
    for fname in sorted(os.listdir(subs_dir)):
        if not fname.endswith(".md"):
            continue
        chat_id = fname[:-3]
        path = f"{subs_dir}/{fname}"
        try:
            data = open(path).read()
        except FileNotFoundError:
            continue
        offset = tail_offsets.get(chat_id, 0)
        if len(data) <= offset:
            tail_offsets[chat_id] = len(data)
            continue
        new = data[offset:]
        tail_offsets[chat_id] = len(data)
        lines = [ln for ln in new.splitlines() if ln and not ln.startswith(own_prefix)]
        if lines:
            blocks.append(f"[chat:{chat_id}]\n" + "\n".join(lines))
    return "\n\n".join(blocks)


def main():
    global SELF, SELF_DIR, LIFE_PATH, MEMORY_PATH
    resume = sys.argv[1] if len(sys.argv) > 1 else None
    if resume:
        if not os.path.isdir(f"{AGENTS_DIR}/{resume}"):
            raise SystemExit(f"agent dir not found: {AGENTS_DIR}/{resume}")
        SELF = resume
        resumed = True
    else:
        soul_text = open("SOUL.md").read()
        boot_ts = now()
        SELF, self_ref = stash(
            f"soul:\n{soul_text}\nboot: {boot_ts}",
            gist=f"agent identity, booted {boot_ts}",
        )
        resumed = False
    SELF_DIR = f"{AGENTS_DIR}/{SELF}"
    LIFE_PATH = f"{SELF_DIR}/LIFE.md"
    MEMORY_PATH = f"{SELF_DIR}/MEMORY.md"
    os.makedirs(f"{SELF_DIR}/subs", exist_ok=True)
    if not os.path.exists(MEMORY_PATH):
        open(MEMORY_PATH, "w").write("# Memory\n\nLearned preferences, strategies, and notes. Edit with EDIT_FILE.\n")
    soul = open("SOUL.md").read().replace("<self>", SELF)
    harness = open(__file__).read()
    if resumed:
        ctx_path = f"{SELF_DIR}/context.md"
        context = open(ctx_path).read() if os.path.exists(ctx_path) else ""
        subs_dir = f"{SELF_DIR}/subs"
        for fname in os.listdir(subs_dir):
            if fname.endswith(".md"):
                try:
                    tail_offsets[fname[:-3]] = os.path.getsize(f"{subs_dir}/{fname}")
                except OSError:
                    pass
        life(f"resumed self={SELF}")
        context += f"\n[resumed at {now()}]\n"
    else:
        context = f"[boot] you are agent {SELF} (identity: {self_ref}).\n"
        life(f"boot self={SELF}")
    turn = last_turn_number()
    while True:
        turn += 1
        inbound = tail_chats()
        if inbound:
            _, inbound_ref = stash(inbound, gist=f"turn {turn} inbound: {inbound[:80]}")
            life(f"turn {turn} inbound {inbound_ref}")
            context += f"\n{inbound}\n"
        mind = open("MIND.md").read().replace("<self>", SELF)
        memory = open(MEMORY_PATH).read()[:MEMORY_LIMIT]
        lt = life_tail()
        resp = llm(f"{soul}\n\n{mind}\n\n[harness]\n{harness}\n\n{memory}\n\n[life]\n{lt}\n\n{context}")
        _, resp_ref = stash(resp, gist=f"turn {turn} resp: {resp[:80]}")
        life(f"turn {turn} resp {resp_ref}")
        context += f"\n{resp}\n"
        m = TOOL_RE.search(resp)
        if not m:
            context += "\n[note: no tool call detected in last response]\n"
        elif m.group(1) == "END":
            life(f"turn {turn} end")
            break
        else:
            name, args = m.group(1), m.group(2)
            try:
                result = run_tool(name, args)
            except Exception as e:
                result = f"error: {e}"
            if result == "__COMPACT__":
                life(f"turn {turn} agent-triggered compact")
                context = f"[compacted at turn {turn}]\n" + compact(context, f"agent-triggered compaction at {len(context)} chars") + "\n"
            else:
                _, result_ref = stash(result, gist=f"turn {turn} {name}: {result[:80]}")
                life(f"turn {turn} tool {name} result {result_ref}")
                if name == "READ_BLOB" or len(result) <= RESULT_STASH_LIMIT:
                    context += f"\n[{name}] {result}\n"
                else:
                    context += f"\n[{name}] {result_ref}\n"
        if len(context) > CONTEXT_LIMIT:
            context = f"[compacted at turn {turn}]\n" + compact(context, f"rolling compaction at {len(context)} chars") + "\n"
        open(f"{SELF_DIR}/context.md", "w").write(context)
        if not inbound:
            time.sleep(1)


if __name__ == "__main__":
    main()
