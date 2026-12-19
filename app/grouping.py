"""Deterministic signatures. Labels, release, device and user never enter a key."""

from dataclasses import dataclass
import re

CAUSE = re.compile(r"^[ \t]*Caused by:[ \t]*", re.M)
METHOD = re.compile(r"^[ \t]*at[ \t]+([^\s(]+)[ \t]*\(", re.M)
LIBRARIES = (
    "android.", "androidx.", "com.android.", "java.", "javax.", "sun.",
    "jdk.", "dalvik.", "libcore.", "kotlin.", "kotlinx.", "okhttp3.", "okio.",
    "com.squareup.", "retrofit2.", "org.json.", "org.jetbrains.",
)
UUID = re.compile(r"\b[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}\b", re.I)
NUMBER = re.compile(r"\bHTTP\s+[1-5]\d\d\b|(?<!\w)-?\d+", re.I)
OBJECT_ID = re.compile(r"(?<=[@{#])[a-fA-F0-9]{5,}\b|\b0x[\da-fA-F]+\b")
GENERATED = re.compile(r"\$\d+\b")
QUERY = re.compile(r"(https?://[^?\s]+)\?\S+")
QUOTED_KEY = re.compile(r'\b(key|id|value|name)\s+("[^"]+"|\x27[^\x27]+\x27)', re.I)


def normalize(message: str) -> str:
    text = QUERY.sub(r"\1", message.strip())
    text = re.sub(r"(?<=\dT)\d{2}(?=:)", "#", text)
    text = re.sub(r"^(Unknown|Invalid|Unsupported) ([\w ]+): [A-Z_]+$", r"\1 \2: <value>", text)
    text = UUID.sub("<id>", text)
    text = OBJECT_ID.sub("<id>", text)
    text = QUOTED_KEY.sub(r"\1 <value>", text)
    # Preserve HTTP status codes and date separators. They often identify a failure.
    text = NUMBER.sub(lambda m: m[0] if m[0].lower().startswith("http") else "#", text)
    return " ".join(text.split())


@dataclass(frozen=True)
class Signature:
    error: str
    message: str
    frames: tuple[str, ...]

    @property
    def title(self) -> str:
        location = ".".join(self.frames[0].split(".")[-2:])
        kind = self.error.rsplit(".", 1)[-1]
        title = f"{kind} in {location}"
        if self.message.startswith("HTTP "):
            return f"{title} · {' '.join(self.message.split()[:2])}"
        if len(self.frames) > 1:
            caller = ".".join(self.frames[1].split(".")[-2:])
            return f"{title} via {caller}"
        return title


def signature(trace: str) -> Signature:
    parts = CAUSE.split(trace)
    root = next(part for part in reversed(parts) if part.strip())
    error, _, message = root.strip().splitlines()[0].partition(":")
    # Prefer the deepest cause that has app calls. A wrapper can supply the
    # calling context when the actual failure only contains runtime frames.
    runtime = []
    for part in reversed(parts):
        methods = [GENERATED.sub("$*", name) for name in METHOD.findall(part)]
        if not runtime:
            runtime = methods
        app = [name for name in methods if not name.startswith(LIBRARIES)]
        if app:
            break
    frames = tuple(dict.fromkeys(app or runtime))[:6] or ("unknown",)
    return Signature(error.strip(), normalize(message), frames)


def similar_values(a: str, b: str) -> bool:
    """Permit a few changing fields on an otherwise identical call path."""
    left, right = a.split(), b.split()
    if len(left) < 4 or len(left) != len(right):
        return False
    changes = [(x, y) for x, y in zip(left, right) if x != y]
    if not changes or 3 * len(changes) > len(left):
        return False
    # Changes to HTTP status, routes, permission names or a literal error
    # description can denote a different bug even at the exact same call site.
    for x, y in changes:
        if "<id>" in x and "<id>" in y and x.partition("<id>")[0] == y.partition("<id>")[0]:
            continue
        if "#" in x and "#" in y and re.sub(r"\d+", "#", x) == re.sub(r"\d+", "#", y):
            continue
        if not all(re.fullmatch(r"[a-zA-Z]+(?:[-_][a-zA-Z]+)+", t) for t in (x, y)):
            return False
    return True


def fallback(a: Signature, b: Signature) -> str | None:
    """Return the corroborating evidence, or decline a speculative merge."""
    if a.error != b.error:
        return None
    x, y = a.frames, b.frames
    if a.message != b.message:
        if x == y and len(x) >= 2 and similar_values(a.message, b.message):
            return "Same call path and message with changing values"
        return None
    if x[0].startswith(LIBRARIES) or y[0].startswith(LIBRARIES):
        return None
    if len(x) >= 2 and x[:2] == y[:2]:
        return "Same cause, method and immediate caller"
    if not a.message:
        return None
    if len(x) >= 2 and len(y) >= 2 and (x[:2] == y[1:3] or y[:2] == x[1:3]):
        return "Same cause and message, with one extra leading method"
    if len(x) >= 2 and len(y) >= 2 and x[1] == y[1]:
        if x[0].rpartition(".")[0] == y[0].rpartition(".")[0]:
            return "Same cause, message, class and caller"
        if len(a.message.split()) >= 3 and x[1:] == y[1:]:
            return "Same cause, distinctive message and caller path after a move"
    return None


@dataclass(frozen=True)
class Match:
    issue_id: int
    reason: str


class Matcher:
    """Use the exact index first. Only compare within the same exception type."""

    def __init__(self, *, all_variants: bool):
        self.all_variants = all_variants
        self.known: dict[Signature, int] = {}
        self.references: dict[str, list[tuple[Signature, int]]] = {}
        self.last_id = 0

    def remember(self, key: Signature, issue_id: int):
        self.known[key] = issue_id
        if self.all_variants or issue_id > self.last_id:
            self.references.setdefault(key.error, []).append((key, issue_id))
        self.last_id = max(self.last_id, issue_id)

    def assign(self, key: Signature) -> Match:
        if key in self.known:
            return Match(self.known[key], "Exact normalized signature")
        candidates = {}
        for reference, issue_id in self.references.get(key.error, ()):
            reason = fallback(reference, key)
            if reason:
                candidates[issue_id] = reason
        if len(candidates) == 1:
            issue_id, reason = candidates.popitem()
        else:
            issue_id = self.last_id + 1
            reason = "Ambiguous match, started separately" if candidates else "First occurrence"
        self.remember(key, issue_id)
        return Match(issue_id, reason)
