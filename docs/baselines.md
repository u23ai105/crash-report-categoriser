# How much can one stack frame tell us?

The supplied week-one sample contains 500 reports covering 37 labelled issues. There are 124,750 unordered pairs of distinct reports, of which 6,922 share a label. To compare grouping rules, we predict a match whenever two reports have the same key. The labels are used only for scoring.

| Key | Groups | Incorrectly joined pairs | Missed pairs | Pairwise F1 |
| --- | ---: | ---: | ---: | ---: |
| Full trace with outer whitespace stripped | 345 | 0 | 5,787 | 28.17% |
| Outer exception type | 23 | 4,683 | 0 | 74.72% |
| Outer exception type and first method | 36 | 426 | 884 | 90.21% |
| Outer exception type and first candidate app method | 37 | 384 | 884 | 90.50% |

For the last two rows the method includes its package and class but excludes the source file and line number. The last row skips methods under `android.`, `androidx.`, `kotlin.`, `kotlinx.`, `java.`, `javax.`, `com.android.`, `dalvik.`, `libcore.` and `sun.`. It uses an empty method when no candidate remains. Third-party libraries can still appear as candidates.

Each group of size n contributes n(n−1)/2 predicted pairs. Apply the same formula to each label within each group to count correctly joined pairs. Pairwise F1 is twice the correct count divided by the sum of predicted and labelled pair counts.

## What the group count hides

- **Shared helper.** The profile and search screens both fail inside `BaseFragment.getBinding` with the same exception message. Their next callers distinguish the two issues. The last rule merges 13 profile reports with 10 search reports, creating 130 incorrect pairs.
- **Different points of failure.** One image-loading issue has 49 reports. The first candidate method is `readAll` in 23, `decode` in 13 and `scale` in 13. All three paths pass through `ImageCache.load` and `ThumbnailView.bind`. The last rule loses 767 true pairs here.
- **Changing details.** The two API issues share the first three app methods. Their HTTP status codes and later callers differ, while query values vary within an issue.

These are exploratory results on one labelled sample. They do not measure how well a rule follows a rename in a later release or transfers to a different app.

## Reproduce the table

With Python 3.10 or newer, run the following from the project root after extracting the sample files.

```sh
python3 experiments/baselines.py data/labelled-sample.txt
```

This experiment reads the labelled file separately from the web application. Its keys are benchmarks, and the app does not use the labels to group incoming reports.

## Normalized signatures and fallback

Run `python -m experiments.compare data/labelled-sample.txt` from the repository root. The script passes only trace strings to the matcher. It compares the resulting partitions to the labels after assignment.

| Variant | Groups | Incorrectly joined pairs | Missed pairs | Pairwise F1 |
| --- | ---: | ---: | ---: | ---: |
| Exact normalized signatures | 53 | 0 | 1,030 | 91.9619% |
| Fallback against original references | 38 | 0 | 2 | 99.9856% |
| Fallback against all known variants | 38 | 0 | 2 | 99.9856% |

All 20 deterministic permutations (seeds 0 through 19) gave the same F1 for both fallback strategies. The two missed pairs came from three reports of a concurrent modification at the same method. There was no message and the callers diverged. Relaxing the caller check could also conflate unrelated failures in shared helpers.

These scores measure the development sample. We inspected it while designing the rules. Shuffling checks sensitivity to order, and cannot establish performance on unseen applications. Later weeks have no ground-truth issue labels.
