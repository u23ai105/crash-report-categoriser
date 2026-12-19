# How a report becomes a ranked issue

## 1. Which reports belong together?

I use a deterministic signature so a developer can inspect a match without a model or a network call. The key combines the deepest exception type, its normalized message and up to six distinct methods in call order. Six is a heuristic that reaches beyond shared helpers while limiting the influence of distant callers. The matcher ignores line numbers, strips URL queries and masks changing values such as UUIDs, object addresses and generated lambda indices. It retains HTTP status codes and the shape of date strings.

The deepest cause can contain only runtime calls. In that case I look outward for the nearest section with application methods. If every section contains only known library calls, I keep runtime methods. This is a package-prefix heuristic, so an unfamiliar library can be mistaken for app code.

Exact matches are cheap. On a miss, I compare original signatures with the same exception. Matching messages need supporting frames, such as an unchanged method and caller, or two frames shifted by a new leading method. For different messages, the entire call path must agree, with at least two methods and only limited value changes. A unique candidate wins. Zero or multiple candidates start a separate issue.

**Evidence.** The week-one sample has 500 reports and 6,922 same-issue pairs. An exception plus the first candidate app method scored 90.50% pairwise F1. It merged different screens calling the same binding helper and split image failures across three methods. Exact normalized keys reached 91.96%. The fallback recovered 1,028 additional pairs, leaving two missed pairs and zero false joins (99.9856% F1). The missed reports had different callers and no message. I kept the conservative rule because a shared helper alone is weak evidence. These are development results on the sample used to refine the rules. [Reproduction and limitations](docs/baselines.md).

## 2. What should a developer fix first?

Sort by distinct known users in the latest file, then distinct users who crashed, then current report count, all descending. The numeric issue ID breaks any remaining tie. A person with repeated crashes counts once in each applicable user count. An anonymous report affects only volume. Quiet issues sort below any active one.

In week four, the widget issue had 886 reports from two known users. The feed issue reached 930 users. Ranking by raw volume rewards retries. Lifetime totals also keep resolved bugs near the top. I use crashes as a tie-breaker because a fixed severity multiplier would require evidence about the relative cost of a crash and a caught error.

## 3. How does identity survive a release?

SQLite assigns a durable issue number independent of the trace. Each accepted signature becomes an exact alias, but only the first signature can justify a new fallback. This prevents a chain of small changes from joining unrelated endpoints. The cost is a possible split after multiple rewrites. Comparing all aliases tied on the labelled sample, but a three-trace regression test shows the drift risk.

In the sample, a draft failure moved from `DraftStore.autosave` to `DraftRepository.persistDraft`. The normalized message and caller survived. The app retains that issue ID and records the reason for the match. An issue is new on its first import, ongoing across consecutive imports, back after a gap and quiet when absent. Each import commits reports and assignments together. Repeating identical bytes never advances the timeline.

## 4. What breaks at 1,000 times the volume?

The first bottleneck I expect is rebuilding cumulative statistics on every dashboard and detail request. In one local run the database grew from 15.8 MB to 69.2 MB over four weeks. Dashboard queries grew from 16 to 67 ms. At similar density 24.4 million reports imply roughly 69 GB. This is a storage estimate, not a measured load test.

I would first maintain per-issue weekly counts and indexed user memberships during import. Summing weekly distinct counts would double-count returning users. If novel signatures also grow, searching every reference of one exception type becomes expensive. An inverted index on caller methods would narrow those candidates. I kept the single SQLite writer for this local workload because each sample import finished in under a second in that run. A server database alone would still leave the repeated aggregation work.
