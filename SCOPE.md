# `maccheck` — Refurbished Mac Health & Buyability CLI

## Goal
A lightweight, one-command macOS CLI tool (distributed via Homebrew) that inspects a Mac's hardware, battery, SSD, thermals, and security locks (Activation Lock / MDM) and outputs a **0–100 buyability score** plus a clear pass/fail report.

## Scoring Breakdown (100 points)
- **Security & Locks (30 pts — Pass/Fail gate):** Activation Lock (`system_profiler SPHardwareDataType`), MDM enrollment (`profiles status -type enrollment`). Any active lock flags a **DO NOT BUY** warning.
- **Battery Health (25 pts):** Cycle count & max capacity (`system_profiler SPPowerDataType` / `ioreg -rn AppleSmartBattery`).
- **Storage & SMART (20 pts):** SMART status & free/total capacity (`diskutil info /`).
- **Hardware & Specs (15 pts):** Chip, RAM, model identifier (`system_profiler SPHardwareDataType`).
- **Peripherals (10 pts):** Wi-Fi, Bluetooth, Thunderbolt/USB-C detection (`system_profiler SPUSBDataType SPThunderboltDataType`).

## Files
- `maccheck.py` — Executable Python 3 CLI (uses only macOS built-in tools + stdlib, zero external dependencies).
- Homebrew formula lives in the tap at [yeswaraditya/homebrew-maccheck](https://github.com/yeswaraditya/homebrew-maccheck).
