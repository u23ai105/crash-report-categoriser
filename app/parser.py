"""Read one report block at a time, including malformed blocks in the count."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
import re

BOUNDARY = re.compile(r"^\s*===+\s*report\b")
HEADER = re.compile(r"===\s+report\s+([^\s=]+)\s+===")
FRAME = re.compile(r"^\s*at\s+[^\s(]+\s*\([^)]*\)", re.MULTILINE)
FIELDS = {"time", "release", "device", "user", "crashed", "issue_id"}


@dataclass(frozen=True)
class Report:
    report_id: str
    occurred_at: str
    release: str
    user_id: str | None
    device: str
    crashed: bool
    trace: str


def parse_block(lines: list[str]) -> Report | None:
    header = HEADER.fullmatch(lines[0].strip())
    if not header:
        return None

    fields = {}
    for index in range(1, len(lines)):
        line = lines[index].strip()
        if not line:
            continue
        key, separator, value = line.partition(":")
        key = key.strip()
        if not separator or key not in FIELDS:
            break
        if key in fields:
            return None
        fields[key] = value.strip()
    else:
        return None

    if not fields.get("release") or not fields.get("device"):
        return None
    if fields.get("crashed") not in ("yes", "no"):
        return None
    timestamp = fields.get("time", "")
    if not re.match(r"^\d{4}-\d\d-\d\d[Tt ]\d\d:\d\d", timestamp):
        return None
    try:
        instant = datetime.fromisoformat(timestamp)
        if instant.tzinfo is None:
            instant = instant.replace(tzinfo=timezone.utc)
        utc = instant.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, OverflowError):
        return None

    trace = "\n".join(lines[index:]).strip()
    if FRAME.match(trace) or not FRAME.search(trace):
        return None
    return Report(header[1], utc, fields["release"], fields.get("user") or None,
                  fields["device"], fields["crashed"] == "yes", trace)


def parse_reports(lines: Iterable[str]) -> Iterator[Report | None]:
    block = []
    for line in lines:
        if BOUNDARY.match(line):
            if block:
                yield parse_block(block)
            block = [line]
        elif block:
            block.append(line.rstrip("\r\n"))
    if block:
        yield parse_block(block)
