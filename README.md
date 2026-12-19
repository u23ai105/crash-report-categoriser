# Crash Report Categoriser

Upload weekly mobile error reports to see which problems affect the most people now. Open an issue to inspect its history, individual stack traces and the reason each report joined it.

[Watch the walkthrough](docs/demo.mp4) · [Design decisions](DESIGN.md) · [Grouping experiments](docs/baselines.md) · [Inito assignment](https://github.com/Inito-Team/hiring-assignments/blob/main/crash-report-categoriser/README.md)

## Start from a clean machine

Tested on Debian GNU/Linux 13 with Python 3.12.16 and Chromium. Install [Python 3.12](https://www.python.org/downloads/) with pip and venv, [Git](https://git-scm.com/downloads), curl and unzip. On macOS or Linux, run the commands below in a terminal. If your interpreter is named `python3.12`, use that name for the venv command.

```sh
git clone https://github.com/u23ai105/crash-report-categoriser.git
cd crash-report-categoriser
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
curl -fL https://raw.githubusercontent.com/Inito-Team/hiring-assignments/main/crash-report-categoriser/sample-data.zip -o sample-data.zip
unzip -j sample-data.zip '*/data/*.txt' -d data
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Open [the dashboard](http://127.0.0.1:8000). FastAPI serves the Jinja2 templates and CSS directly. SQLite is included with Python. No frontend build, database service, API keys or model downloads are needed. To run with other files, skip the download and extraction commands.

## Review four weeks

1. Choose `data/reports-week1.txt` and click **Import file**. Check the added, duplicate and invalid counts.
2. Import weeks 2, 3 and 4 individually in that order. The table below shows the expected results on the supplied sample. Keep `labelled-sample.txt` for evaluation.
3. Click a status to filter the list. In week two, issue #21 is quiet. In week three, select **Back** to see it return with the same ID.
4. Open any issue to see first and last timestamps in UTC, releases, lifetime totals, weekly impact and an expanded trace. Browse all reports in pages of 25.
5. Stop the server with Ctrl+C. Restart it with the same Uvicorn command to resume. To start a different app or dataset, choose **Reset data** and confirm **Clear all data**.

| File | Added | Duplicate | Invalid | New | Ongoing | Back | Quiet |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Week 1 | 5,525 | 54 | 19 | 38 | 0 | 0 | 0 |
| Week 2 | 6,275 | 71 | 19 | 3 | 37 | 0 | 1 |
| Week 3 | 6,272 | 52 | 19 | 1 | 38 | 1 | 2 |
| Week 4 | 6,338 | 76 | 19 | 0 | 37 | 0 | 5 |

The last four columns are observed outputs. Only the separate week-one sample has reference labels. On those 500 reports the matcher formed 38 groups for 37 labels, missing two same-issue pairs and incorrectly joining none. The sample informed development, so its 99.9856% pairwise F1 does not estimate accuracy on unseen apps.

## Assumptions

- This is a local, single-workspace tool. The database at `instance/reports.sqlite3` contains full traces. Keep it private and run the server on localhost.
- Import order defines weeks. An identical file, even if renamed, returns a duplicate summary without advancing the week. Files without report headers are ignored. A different file with recognizable blocks counts as a week even when every block is invalid or duplicated.
- The reader expects UTF-8 text and Android-style traces. It accepts reordered fields, optional users, varying whitespace and timestamps with or without offsets. Missing offsets mean UTC. A trace needs an error line and at least one method frame. A malformed report marker ends the preceding block.
- Only valid reports reserve their IDs. User counts exclude missing IDs. Issues rank by distinct users affected this week, then distinct users who crashed, then weekly reports. Issue IDs resolve ties. Each issue retains its original reference for new matches.

## Run tests and reproduce the evaluation

From the repository root with the virtual environment active, run the following. Unit tests use temporary databases. The last three commands use the extracted sample data. The last command checks all four imports, assignment totals and ranking in a separate temporary database.

```sh
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python experiments/baselines.py data/labelled-sample.txt
python -m experiments.compare data/labelled-sample.txt
python -m experiments.verify_weeks data
```

## AI assistance

I used OpenAI Codex to inspect the sample, compare grouping approaches, implement the web app, write tests and documentation, and automate the browser walkthrough. I chose the Python web stack, SQLite, tolerant parsing, repeat-file handling and the two-stage matcher. Codex implemented the recommended original-reference and ranking policies. The application runs locally without AI calls.
