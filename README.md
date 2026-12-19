# Crash Report Categoriser

This project follows the [Inito assignment](https://github.com/Inito-Team/hiring-assignments/blob/main/crash-report-categoriser/README.md). The goal is to turn weekly mobile error reports into a prioritised list of issues with stable identities across releases.

## Run locally

Tested on Debian GNU/Linux 13 with Python 3.12.16. Install Python 3.12 with pip and venv support. From a terminal in the cloned repository, run the following on Linux or macOS.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn app.main:original_reference --factory --host 127.0.0.1 --port 8000
```

Open [the local dashboard](http://127.0.0.1:8000). The Python server renders Jinja2 templates. There is no frontend build or separate database process.

## Get the sample data

Download the [sample ZIP](https://raw.githubusercontent.com/Inito-Team/hiring-assignments/main/crash-report-categoriser/sample-data.zip). On Linux or macOS with curl and unzip installed, run these commands from the repository root.

```sh
curl -fL https://raw.githubusercontent.com/Inito-Team/hiring-assignments/main/crash-report-categoriser/sample-data.zip -o sample-data.zip
unzip -j sample-data.zip '*/data/*.txt' -d data
```

Process the four numbered files in order. The labelled sample is a subset of week one. Keep it separate for [grouping experiments](docs/baselines.md).

## Development status

Upload `reports-week1.txt` through `reports-week4.txt` in order with **Import file**. Select an issue for timestamps, releases, an expanded example trace and all associated reports in pages of 25. **Reset data** clears the active database after confirmation.

This checkpoint compares two approaches to renamed code. The command above previews the original reference. To compare against every known signature, substitute `app.main:all_references` in that command. Each preview has a separate database so their histories never mix. The list currently displays issue IDs in order of creation while the ranking policy is under review.

| Week | Added | Duplicates | Invalid |
| --- | ---: | ---: | ---: |
| 1 | 5,525 | 54 | 19 |
| 2 | 6,275 | 71 | 19 |
| 3 | 6,272 | 52 | 19 |
| 4 | 6,338 | 76 | 19 |

## Import assumptions

- Each preview uses a local SQLite file (`instance/reports.sqlite3` or `instance/variants.sqlite3`). A transaction commits all changes for one week together. Import order defines the timeline.
- Repeating identical bytes, even under another filename, shows a repeat summary and keeps the current week. A file without any report headers is ignored.
- The UTF-8 reader starts a new block at each report marker. Field order and surrounding spaces may vary. Timestamps without an offset are interpreted as UTC. A trace needs an error line followed by at least one Android-style stack frame.
- Only valid reports reserve an ID. Missing users are excluded from distinct-user counts. The labelled sample is for evaluation only.

## Tests

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python experiments/baselines.py data/labelled-sample.txt
python -m experiments.compare data/labelled-sample.txt
```

## AI assistance

I used OpenAI Codex to inspect the supplied files, run grouping experiments, implement the Python web interface and SQLite imports, write tests and document the results. I chose the stack, parser behaviour, repeat-upload policy and exact signatures with a conservative fallback.
