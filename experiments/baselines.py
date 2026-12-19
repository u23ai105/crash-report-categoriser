"""Reproduce the four week-one comparisons. Only this experiment reads issue_id."""

import argparse
from collections import Counter
from collections.abc import Hashable, Iterable
from dataclasses import dataclass
from math import comb
from pathlib import Path
import re

FRAME = re.compile(r"^\s*at ([^\s(]+)", re.MULTILINE)
PLATFORM = (
    "android.", "androidx.", "kotlin.", "kotlinx.", "java.", "javax.",
    "com.android.", "dalvik.", "libcore.", "sun.",
)


@dataclass(frozen=True)
class Score:
    groups: int
    correct: int
    joined_in_error: int
    missed: int

    @property
    def f1(self) -> float:
        total = 2 * self.correct + self.joined_in_error + self.missed
        return 2 * self.correct / total if total else 1.0


def pairs(counts: Counter) -> int:
    return sum(comb(n, 2) for n in counts.values())


def evaluate(labels: Iterable[str], keys: Iterable[Hashable]) -> Score:
    # Intersections of predicted and true groups count each correct pair once.
    actual, predicted, intersections = Counter(), Counter(), Counter()
    for label, key in zip(labels, keys, strict=True):
        actual[label] += 1
        predicted[key] += 1
        intersections[label, key] += 1
    correct = pairs(intersections)
    return Score(len(predicted), correct, pairs(predicted) - correct, pairs(actual) - correct)


def sample(path: Path):
    for block in re.split(r"^=== report .+? ===$", path.read_text(encoding="utf-8"), flags=re.M)[1:]:
        metadata, trace = block.strip().split("\n\n", 1)
        label = re.search(r"^issue_id: (.+)$", metadata, flags=re.M)
        if not label:
            raise ValueError("Expected the labelled sample, found a report without issue_id")
        yield label[1], trace


def baseline_keys(trace: str):
    exception = trace.splitlines()[0].partition(":")[0]
    frames = FRAME.findall(trace)
    first = frames[0] if frames else ""
    candidate = next((frame for frame in frames if not frame.startswith(PLATFORM)), "")
    return {
        "Full trace": trace,
        "Exception": exception,
        "Exception + first method": (exception, first),
        "Exception + app candidate": (exception, candidate),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    examples = list(sample(parser.parse_args().path))
    if not examples:
        parser.error("No labelled reports found")
    labels = [label for label, _ in examples]
    predictions = [baseline_keys(trace) for _, trace in examples]
    print(f"{len(labels)} reports, {len(set(labels))} labels, {pairs(Counter(labels))} true pairs")
    print(f"{'Key':28} {'Groups':>7} {'Wrong':>7} {'Missed':>7} {'F1':>8}")
    for name in predictions[0]:
        score = evaluate(labels, (row[name] for row in predictions))
        print(f"{name:28} {score.groups:7} {score.joined_in_error:7} {score.missed:7} {score.f1:8.2%}")
