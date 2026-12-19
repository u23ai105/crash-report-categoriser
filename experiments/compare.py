"""Evaluate using only stack traces as inputs and issue labels as ground truth."""

import argparse
from pathlib import Path
from random import Random

from app.grouping import Matcher, signature
from .baselines import evaluate, sample


def predict(keys, all_variants):
    matcher = Matcher(all_variants=all_variants)
    return [matcher.assign(key).issue_id for key in keys]


def compare(path: Path):
    examples = list(sample(path))
    labels = [label for label, _ in examples]
    keys = [signature(trace) for _, trace in examples]
    print(f"{len(keys)} reports with {len(set(labels))} labels")
    for name, values in [
        ("Exact only", keys),
        ("Original reference", predict(keys, False)),
        ("All variants", predict(keys, True)),
    ]:
        result = evaluate(labels, values)
        print(f"{name:20} {result.groups} groups, {result.joined_in_error} incorrect pairs, "
              f"{result.missed} missed pairs, F1 {result.f1:.4%}")
    for variants in [False, True]:
        results = []
        for seed in range(20):
            order = list(range(len(keys)))
            Random(seed).shuffle(order)
            predictions = predict([keys[i] for i in order], variants)
            results.append(evaluate([labels[i] for i in order], predictions).f1)
        print(f"{variants=}, 20 shuffles: F1 {min(results):.4%} to {max(results):.4%}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    compare(parser.parse_args().path)
