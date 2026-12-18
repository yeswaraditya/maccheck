# maccheck

One-command health and buyability check for refurbished Macs.

## Features
- **Security & Locks:** Checks Activation Lock and MDM enrollment.
- **Battery Health:** Reports cycle count, max capacity %, and condition.
- **Storage:** Checks disk SMART status.
- **Score:** Outputs a `0–100` buyability score.

## Usage
```bash
./maccheck.py
./maccheck.py --json
./maccheck.py --save --json
./maccheck.py --stress --no-color
./maccheck.py --version
```

## Install with Homebrew
```bash
brew tap yeswaraditya/maccheck && brew install maccheck
```

## Flags
- `--json`: Print the report as machine-readable JSON.
- `--save`: Save the report as `maccheck-report.txt`; with `--json`, save as `maccheck-report.json`.
- `--stress`: Run a 10-second multi-core thermal and throttling test.
- `--no-color`: Disable ANSI colors in terminal output.
- `--version`: Print the installed version and exit.
- `--help` (or `-h`): Show usage and available flags.

## License
MIT
