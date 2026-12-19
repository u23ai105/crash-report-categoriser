# Crash Report Categoriser

This project follows the [Inito assignment](https://github.com/Inito-Team/hiring-assignments/blob/main/crash-report-categoriser/README.md). The goal is to turn weekly mobile error reports into a prioritised list of issues with stable identities across releases.

## Get the sample data

Download the [sample ZIP](https://raw.githubusercontent.com/Inito-Team/hiring-assignments/main/crash-report-categoriser/sample-data.zip). On Linux or macOS with curl and unzip installed, run these commands from the repository root.

```sh
curl -fL https://raw.githubusercontent.com/Inito-Team/hiring-assignments/main/crash-report-categoriser/sample-data.zip -o sample-data.zip
unzip -j sample-data.zip '*/data/*.txt' -d data
```

Process the four numbered files in order. The labelled sample is a subset of week one. Keep it separate for [grouping experiments](docs/baselines.md).

## Development status

The first experiments measure how simple grouping rules perform. The application is still under development.

## AI assistance

I used OpenAI Codex to inspect the supplied files, run the initial grouping experiments and document the results.
