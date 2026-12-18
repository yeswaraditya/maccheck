# maccheck

One-command health and buyability check for refurbished Macs.

## Install (One-Time)
```bash
brew install yeswaraditya/maccheck/maccheck
```

## Update (One Command)
```bash
maccheck --update
```
*(No need to remember `brew update` or tap names—`maccheck --update` handles it for you.)*

## User Manual
Run `maccheck --manual` in your terminal anytime, or use the quick reference below:

| Command / Flag | What it does |
| :--- | :--- |
| `maccheck` | Run the full hardware, battery, disk, and security check |
| `maccheck --manual` | Show the built-in user manual and scoring guide |
| `maccheck --update` | Update `maccheck` to the latest version via Homebrew |
| `maccheck --save` | Save the report to `maccheck-report.txt` |
| `maccheck --json` | Output machine-readable JSON (pair with `--save` for `.json`) |
| `maccheck --stress` | Run a 10-second multi-core thermal and throttling test |
| `maccheck --watch` | Live 2-second monitor for battery, swap, and thermal status |
| `maccheck --compare <file.json>` | Compare this Mac against a saved `maccheck --json` report |
| `maccheck --price <asking>` | Suggest a fair offer based on battery health |
| `maccheck --no-color` | Disable ANSI colors in terminal output |
| `maccheck --version` | Print the installed version |
| `maccheck --help` (`-h`) | Show short usage summary |

## How the 0–100 Score Works
- **Starts at 100** and deducts points for red flags:
  - Activation Lock ON: **-30 pts**
  - MDM Enrolled: **-30 pts**
  - Disk SMART Failing: **-20 pts**
  - Battery < 80% Health: **-15 pts**
  - No Display Detected: **-10 pts**
- **Verdict:** `BUY` if score >= 80 with no warnings; otherwise `CAUTION / INSPECT`.

## License
MIT
