"""Test: ref escaping round-trips and double compact/uncompact."""
import re, hashlib

# --- same escape scheme as agent.py ---
REF_RE = re.compile(r'◱hash=(\w+) gist=[^◲]*◲')
_ESC = {'➀': '◰', '➁': '◳', '➂': '◱', '➃': '◲'}
_RESC = {v: k for k, v in _ESC.items()}

def escape_refs(text):
    return re.sub(r'[◰◳◱◲]', lambda m: '◰' + _RESC[m.group()] + '◳', text)

def unescape_refs(text):
    return re.sub(r'◰([➀➁➂➃])◳', lambda m: _ESC[m.group(1)], text)

# --- minimal stash/blob for testing ---
blobs = {}

def stash(content, gist=""):
    body = f"---\ngist: {gist}\n---\n{content}"
    h = hashlib.sha256(body.encode()).hexdigest()[:12]
    blobs[h] = body
    safe = escape_refs(gist.replace("\n", " "))[:101]
    return h, f"◱hash={h} gist={safe}◲"

def blob_body(h):
    text = blobs[h]
    return text.split("\n---\n", 1)[1] if "\n---\n" in text else text

def uncompact(context, h):
    for m in REF_RE.finditer(context):
        if m.group(1) == h:
            return context[:m.start()] + blob_body(h) + context[m.end():]
    return None


# === Test 1: basic escape/unescape round-trip ===
print("Test 1: escape/unescape round-trip")
for original in ["hello ◱ world ◲", "◰ and ◳", "◰➀◳ already escaped", "◱hash=abc gist=foo◲"]:
    escaped = escape_refs(original)
    assert '◱' not in escaped or '◱' not in original, f"structural char leaked: {escaped}"
    restored = unescape_refs(escaped)
    assert restored == original, f"round-trip failed: {original!r} -> {escaped!r} -> {restored!r}"
    print(f"  {original!r} -> {escaped!r} -> {restored!r} OK")

# === Test 2: double escape/unescape ===
print("\nTest 2: double escape/unescape")
original = "◱hash=abc gist=foo◲"
e1 = escape_refs(original)
e2 = escape_refs(e1)
u1 = unescape_refs(e2)
u2 = unescape_refs(u1)
assert u2 == original, f"double round-trip failed: {original!r}"
print(f"  {original!r} -> e1 -> e2 -> u1 -> u2 = {u2!r} OK")

# === Test 3: escaped refs don't match REF_RE ===
print("\nTest 3: escaped refs are inert")
ref_text = "◱hash=abc123 gist=some text◲"
escaped = escape_refs(ref_text)
assert REF_RE.search(escaped) is None, f"escaped ref matched REF_RE: {escaped}"
print(f"  escaped {escaped!r} — no REF_RE match OK")

# === Test 4: double compact/uncompact (the gettysburg scenario) ===
print("\nTest 4: double compact then double uncompact")

original = "the gettysburg address says: four score and seven years ago, our forefathers etc etc etc."
print(f"  original: {original}")

h1, ref1 = stash("four score and seven years ago", gist="a while ago")
after_first_compact = f"the gettysburg address says: {ref1} our forefathers etc etc etc."
print(f"  after 1st compact: {after_first_compact}")

h2, ref2 = stash(after_first_compact, gist="gettysburg address reference")
after_second_compact = ref2
print(f"  after 2nd compact: {after_second_compact}")

body2 = blob_body(h2)
assert body2 == after_first_compact, "blob body doesn't match stashed content!"
assert "◱" in body2, "inner ref delimiter lost in blob body!"
print(f"  blob body has live inner ref: OK")

after_first_uncompact = uncompact(after_second_compact, h2)
assert after_first_uncompact is not None, "outer uncompact failed!"
assert after_first_uncompact == after_first_compact, "first uncompact didn't restore verbatim!"
print(f"  1st uncompact restored verbatim: OK")

inner_match = REF_RE.search(after_first_uncompact)
assert inner_match and inner_match.group(1) == h1, "inner ref not found after first uncompact!"
print(f"  inner ref {h1} found: OK")

after_second_uncompact = uncompact(after_first_uncompact, h1)
assert after_second_uncompact is not None, "inner uncompact failed!"
assert "four score and seven years ago" in after_second_uncompact, "original text lost!"
print(f"  2nd uncompact restored original: OK")

# === Test 5: escaped data in context doesn't interfere ===
print("\nTest 5: escaped tool result in context with live refs")
h3, ref3 = stash("live content here", gist="live ref")
# simulate: context has a live ref and an escaped copy from a tool result
context = f"live: {ref3}\ntool result: {escape_refs(ref3)}\n"
# REF_RE should only match the live one
matches = list(REF_RE.finditer(context))
assert len(matches) == 1, f"expected 1 match, got {len(matches)}"
assert matches[0].group(1) == h3, "matched wrong ref"
print(f"  1 live ref matched, escaped copy inert: OK")

print("\n=== ALL PASSED ===")
