# maccheck

One-command health and buyability check for refurbished Macs.

## Features
- **Security & Locks:** Checks Activation Lock and MDM enrollment.
- **Battery Health:** Reports cycle count, max capacity %, and condition.
- **Storage:** Checks disk SMART status.
- **Score:** Outputs a `0–100` buyability score (`--json` supported).

## Usage
```bash
./maccheck.py
./maccheck.py --json
```

## License
MIT
