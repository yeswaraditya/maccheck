#!/usr/bin/env python3
"""maccheck: One-command terminal health & buyability check for refurbished Macs."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time


VERSION = "0.4.0"


def run(cmd: list[str], timeout: int = 10) -> str:
    try:
        return subprocess.check_output(cmd, stderr=subprocess.DEVNULL, text=True, timeout=timeout)
    except Exception:
        return ""


def check_hardware() -> dict:
    out = run(["system_profiler", "SPHardwareDataType", "-json"])
    info = {}
    try:
        data = json.loads(out).get("SPHardwareDataType", [{}])[0]
        info["model"] = data.get("machine_name", "Unknown")
        info["identifier"] = data.get("machine_model", "Unknown")
        info["chip"] = data.get("chip_type") or data.get("cpu_type", "Unknown")
        info["ram"] = data.get("physical_memory", "Unknown")
        info["activation_lock"] = data.get("activation_lock_status", "Unknown")
    except Exception:
        pass
    return info


def check_mdm() -> str:
    out = run(["profiles", "status", "-type", "enrollment"])
    if "MDM enrollment: Yes" in out:
        return "Enrolled (FAIL)"
    if "MDM enrollment: No" in out:
        return "None (PASS)"
    return "Unknown"


def check_battery() -> dict:
    out = run(["system_profiler", "SPPowerDataType", "-json"])
    bat = {"cycles": None, "health_pct": None, "condition": "Unknown", "charger_watts": None}
    try:
        items = json.loads(out).get("SPPowerDataType", [])
        for item in items:
            if "sppower_battery_charge_info" in item or "sppower_battery_health_info" in item:
                hi = item.get("sppower_battery_health_info", {})
                bat["cycles"] = hi.get("sppower_battery_cycle_count")
                bat["condition"] = hi.get("sppower_battery_health", "Unknown")
                cap = hi.get("sppower_battery_health_maximum_capacity", "")
                m = re.search(r"(\d+)%", str(cap))
                if m:
                    bat["health_pct"] = int(m.group(1))
            if "sppower_ac_charger_watts" in item:
                bat["charger_watts"] = item.get("sppower_ac_charger_watts")
    except Exception:
        pass
    return bat


def check_swap_and_thermal() -> dict:
    swap_out = run(["sysctl", "vm.swapusage"]).strip()
    swap_used = "Unknown"
    m = re.search(r"used\s*=\s*([0-9.]+[MG])", swap_out)
    if m:
        swap_used = m.group(1)

    therm_out = run(["pmset", "-g", "thermlog"])
    thermal = "Normal"
    if "CPU_Speed_Limit" in therm_out:
        m2 = re.search(r"CPU_Speed_Limit\s*=\s*(\d+)", therm_out)
        if m2 and int(m2.group(1)) < 100:
            thermal = f"Throttled ({m2.group(1)}%)"
    return {"swap_used": swap_used, "thermal": thermal}


def check_disk() -> dict:
    out = run(["diskutil", "info", "/"])
    smart = "Unknown"
    for line in out.splitlines():
        if "SMART Status" in line:
            smart = line.split(":", 1)[-1].strip()

    # Quick 64 MB sequential write/read test in temp dir
    write_mb_s = None
    read_mb_s = None
    chunk = b"\x00" * (1024 * 1024)
    fd, path = tempfile.mkstemp(prefix="maccheck_")
    try:
        t0 = time.perf_counter()
        with os.fdopen(fd, "wb") as f:
            for _ in range(64):
                f.write(chunk)
            f.flush()
            os.fsync(f.fileno())
        t1 = time.perf_counter()
        write_mb_s = round(64 / max(t1 - t0, 0.001), 1)

        t2 = time.perf_counter()
        with open(path, "rb") as f:
            while f.read(1024 * 1024):
                pass
        t3 = time.perf_counter()
        read_mb_s = round(64 / max(t3 - t2, 0.001), 1)
    except Exception:
        pass
    finally:
        if os.path.exists(path):
            os.remove(path)

    return {"smart": smart, "write_mb_s": write_mb_s, "read_mb_s": read_mb_s, "nvme_wear": check_nvme_wear()}


def check_nvme_wear() -> str:
    out = run(["smartctl", "-a", "/dev/disk0"])
    if not out:
        return "N/A (install smartmontools for TBW)"
    m = re.search(r"Percentage Used:\s*(\d+%)", out)
    return f"{m.group(1)} used" if m else "Available"


def check_peripherals() -> dict:
    out = run(["system_profiler", "SPDisplaysDataType", "SPBluetoothDataType", "SPAudioDataType", "SPThunderboltDataType", "SPCameraDataType", "-json"], timeout=15)
    periph = {"displays": 0, "bluetooth": False, "audio_devices": 0, "thunderbolt_ports": 0, "cameras": 0, "wifi": "Unknown"}
    try:
        data = json.loads(out)
        displays = data.get("SPDisplaysDataType", [])
        for gpu in displays:
            periph["displays"] += len(gpu.get("spdisplays_ndrvs", []))
        bt = data.get("SPBluetoothDataType", [])
        periph["bluetooth"] = len(bt) > 0
        audio = data.get("SPAudioDataType", [])
        for item in audio:
            periph["audio_devices"] += len(item.get("_items", []))
        tb = data.get("SPThunderboltDataType", [])
        periph["thunderbolt_ports"] = len(tb)
        cams = data.get("SPCameraDataType", [])
        periph["cameras"] = len(cams)
    except Exception:
        pass
    wifi_out = run(["networksetup", "-getairportpower", "en0"])
    if "On" in wifi_out:
        periph["wifi"] = "On"
    elif "Off" in wifi_out:
        periph["wifi"] = "Off"
    return periph


def check_cpu_quick() -> float:
    t0 = time.perf_counter()
    data = b"maccheck" * 1024
    for _ in range(2500):
        hashlib.sha256(data).digest()
    return round(time.perf_counter() - t0, 2)


def _stress_worker(end_t: float) -> None:
    data = b"maccheck-stress" * 512
    while time.perf_counter() < end_t:
        hashlib.sha256(data).digest()


def run_stress_test(seconds: int = 10) -> dict:
    import multiprocessing
    stop_at = time.perf_counter() + seconds
    workers = min(os.cpu_count() or 4, 16)
    procs = [multiprocessing.Process(target=_stress_worker, args=(stop_at,)) for _ in range(workers)]
    try:
        for p in procs:
            p.start()
        for p in procs:
            p.join(timeout=seconds + 5)
    finally:
        for p in procs:
            if p.is_alive():
                p.terminate()
                p.join(timeout=2)

    failed = [p.exitcode for p in procs if p.exitcode not in (0, None)]
    load = check_swap_and_thermal()
    return {
        "duration_s": seconds,
        "thermal_after": load.get("thermal"),
        "status": "ok" if not failed else f"worker_error({failed[0]})",
    }


def check_security_integrity() -> dict:
    sip = run(["csrutil", "status"]).strip()
    fv = run(["fdesetup", "status"]).strip()
    gk = run(["spctl", "--status"]).strip()
    return {
        "sip": "Enabled" if "enabled" in sip.lower() else ("Disabled" if "disabled" in sip.lower() else "Unknown"),
        "filevault": "On" if "on" in fv.lower() else ("Off" if "off" in fv.lower() else "Unknown"),
        "gatekeeper": "Enabled" if "enabled" in gk.lower() else ("Disabled" if "disabled" in gk.lower() else "Unknown"),
    }


def estimate_battery_lifespan(bat: dict) -> str:
    pct = bat.get("health_pct")
    cycles = bat.get("cycles")
    if pct is None:
        return "Unknown"
    if pct < 80 or (cycles is not None and cycles >= 1000):
        return "0 days (Service / Replace now)"
    rem_cycles = max(0, 1000 - (cycles or 0))
    # Assume ~0.7 cycles/day average usage
    est_days = int(rem_cycles / 0.7)
    return f"~{est_days} days (~{rem_cycles} cycles left to 1000)"


def recommend_macos(hw: dict) -> str:
    ram_str = str(hw.get("ram", ""))
    chip = str(hw.get("chip", ""))
    m = re.search(r"(\d+)\s*GB", ram_str, re.I)
    ram_gb = int(m.group(1)) if m else 8
    if ram_gb <= 8:
        return "macOS 15 (Sequoia) or 14 (Sonoma) — best for 8 GB RAM (newer versions may cause heavy swap with AI/Electron apps)"
    if "Apple" in chip and ram_gb >= 16:
        return "Latest macOS (16+ GB RAM handles modern releases smoothly)"
    return "macOS 14 (Sonoma) / 15 (Sequoia)"


def self_update() -> int:
    print("Checking for updates via Homebrew...")
    if not shutil.which("brew"):
        print("Homebrew not found. If you installed via git, run: git pull")
        return 1
    res = subprocess.run(["brew", "update"], check=False)
    if res.returncode != 0:
        print("Failed to run 'brew update'.")
        return res.returncode
    res = subprocess.run(["brew", "upgrade", "yeswaraditya/maccheck/maccheck"], check=False)
    if res.returncode != 0:
        print("Failed to upgrade maccheck via Homebrew.")
        return res.returncode
    print("maccheck update complete.")
    return 0


def print_manual() -> None:
    print(
        "maccheck — User Manual\n"
        "======================\n\n"
        "1. QUICK START\n"
        "  maccheck                  Run the full hardware, battery, disk & security check\n"
        "  maccheck --save           Save the report to maccheck-report.txt\n"
        "  maccheck --update         Update maccheck to the latest version (one command)\n\n"
        "2. ALL COMMANDS & FLAGS\n"
        "  --json                    Output machine-readable JSON (pair with --save for .json)\n"
        "  --stress                  Run a 10-second multi-core CPU thermal/throttling test\n"
        "  --watch                   Live 2-second monitor for battery, swap & thermal status\n"
        "  --compare <file.json>     Compare this Mac against a saved maccheck --json report\n"
        "  --price <asking>          Suggest a fair offer based on battery health\n"
        "  --no-color                Disable ANSI colors in terminal output\n"
        "  --manual (or manual)      Show this user manual\n"
        "  --update (or update)      Upgrade maccheck via Homebrew\n"
        "  --version                 Show installed version\n"
        "  --help (or -h)            Show short usage summary\n\n"
        "3. HOW THE 0-100 SCORE WORKS\n"
        "  Starts at 100 and deducts points for red flags:\n"
        "    - Activation Lock ON:   -30 pts\n"
        "    - MDM Enrolled:         -30 pts\n"
        "    - Disk SMART Failing:   -20 pts\n"
        "    - Battery < 80% Health: -15 pts\n"
        "    - No Display Detected:  -10 pts\n"
        "  Verdict: BUY if score >= 80 with no warnings; otherwise CAUTION / INSPECT.\n\n"
        "4. TIPS FOR BUYING A USED MAC\n"
        "  - Always check Activation Lock and MDM Status first (avoid locked Macs).\n"
        "  - Run 'maccheck --stress' to catch overheating or clogged fans.\n"
        "  - Use 'maccheck --price 650' to estimate a fair offer if the battery is worn.\n"
    )


def main() -> int:
    args = sys.argv[1:]
    if "-h" in args or "--help" in args:
        print(
            "maccheck — One-command health & buyability check for refurbished Macs\n\n"
            "Usage:\n"
            "  maccheck                  Run full terminal check\n"
            "  maccheck --manual         Show full user manual & scoring guide\n"
            "  maccheck --update         Update maccheck to the latest version\n"
            "  maccheck --json           Output machine-readable JSON\n"
            "  maccheck --save           Save report to maccheck-report.txt (or .json with --json)\n"
            "  maccheck --stress         Run a 10s multi-core thermal/throttling test\n"
            "  maccheck --watch          Live terminal monitor (swap, thermal, battery)\n"
            "  maccheck --compare <file> Compare against a saved JSON report\n"
            "  maccheck --price <amount> Suggest a fair offer based on battery health\n"
            "  maccheck --no-color       Disable ANSI colors\n"
            "  maccheck --version        Show version\n"
        )
        return 0
    if "--manual" in args or "manual" in args:
        print_manual()
        return 0
    if "--update" in args or "update" in args:
        return self_update()
    if "--version" in args:
        print(f"maccheck {VERSION}")
        return 0
    if "--watch" in args:
        print("maccheck --watch (press Ctrl+C to stop)")
        try:
            while True:
                bat = check_battery()
                load = check_swap_and_thermal()
                ts = time.strftime("%H:%M:%S")
                print(f"[{ts}] Battery: {bat.get('health_pct')}% | Swap: {load.get('swap_used')} | Thermal: {load.get('thermal')}", flush=True)
                time.sleep(2)
        except KeyboardInterrupt:
            return 0

    as_json = "--json" in args
    save_report = "--save" in args
    do_stress = "--stress" in args
    use_color = sys.stdout.isatty() and "--no-color" not in args and not as_json

    G = "\033[92m" if use_color else ""
    Y = "\033[93m" if use_color else ""
    R = "\033[91m" if use_color else ""
    B = "\033[1m" if use_color else ""
    RST = "\033[0m" if use_color else ""

    hw = check_hardware()
    mdm = check_mdm()
    bat = check_battery()
    disk = check_disk()
    periph = check_peripherals()
    cpu_s = check_cpu_quick()
    sec = check_security_integrity()
    bat_life = estimate_battery_lifespan(bat)
    rec_os = recommend_macos(hw)
    sys_load = check_swap_and_thermal()
    stress_res = run_stress_test(10) if do_stress else None

    score = 100
    warnings = []

    if "enabled" in str(hw.get("activation_lock", "")).lower():
        score -= 30
        warnings.append("Activation Lock is ENABLED")
    if "Enrolled" in mdm:
        score -= 30
        warnings.append("MDM enrollment detected")
    if bat["health_pct"] is not None and bat["health_pct"] < 80:
        score -= 15
        warnings.append(f"Battery health below 80% ({bat['health_pct']}%)")
    if disk["smart"] not in ("Verified", "Not Supported"):
        score -= 20
        warnings.append(f"Disk SMART status: {disk['smart']}")
    if periph["displays"] == 0:
        score -= 10
        warnings.append("No display detected")

    score = max(0, score)
    verdict = "BUY" if score >= 80 and not warnings else "CAUTION / INSPECT"

    if as_json:
        payload = json.dumps({
            "version": VERSION,
            "hardware": hw,
            "mdm": mdm,
            "battery": bat,
            "disk": disk,
            "peripherals": periph,
            "cpu_bench_s": cpu_s,
            "security": sec,
            "battery_lifespan": bat_life,
            "recommended_macos": rec_os,
            "swap_and_thermal": sys_load,
            "stress_test": stress_res,
            "score": score,
            "verdict": verdict,
            "warnings": warnings,
        }, indent=2)
        print(payload)
        if save_report:
            with open("maccheck-report.json", "w") as f:
                f.write(payload + "\n")
            print("Saved to maccheck-report.json", file=sys.stderr)
        return 0

    v_col = G if verdict == "BUY" else Y
    lines = [
        f"\n{B}=== maccheck v{VERSION} Report ==={RST}",
        f"Model:           {hw.get('model')} ({hw.get('identifier')})",
        f"Chip / RAM:      {hw.get('chip')} / {hw.get('ram')}",
        f"Activation Lock: {hw.get('activation_lock')}",
        f"MDM Status:      {mdm}",
        f"Battery:         {bat.get('health_pct')}% ({bat.get('cycles')} cycles, {bat.get('condition')}) -> {bat_life}",
        f"Disk SMART:      {disk.get('smart')} (Write: {disk.get('write_mb_s')} MB/s, Read: {disk.get('read_mb_s')} MB/s)",
        f"Peripherals:     Displays: {periph.get('displays')} | Bluetooth: {periph.get('bluetooth')} | Audio: {periph.get('audio_devices')} | Cam: {periph.get('cameras')} | Wi-Fi: {periph.get('wifi')} | TB: {periph.get('thunderbolt_ports')}",
        f"Security:        SIP: {sec.get('sip')} | FileVault: {sec.get('filevault')} | Gatekeeper: {sec.get('gatekeeper')}",
        f"Charger / Load:  Charger: {bat.get('charger_watts') or 'Not plugged in'} | Swap Used: {sys_load.get('swap_used')} | Thermal: {sys_load.get('thermal')}",
        f"CPU Quick Bench: {cpu_s}s",
        f"Recommended OS:  {rec_os}",
    ]
    if stress_res:
        lines.append(f"Stress Test:     {stress_res.get('duration_s')}s -> Thermal: {stress_res.get('thermal_after')}")
    if "--compare" in args:
        idx = args.index("--compare")
        if idx + 1 < len(args):
            try:
                with open(args[idx + 1]) as cf:
                    other = json.load(cf)
                diff = score - int(other.get("score", 0))
                sign = "+" if diff >= 0 else ""
                lines.append(f"Compare:         This Mac ({score}/100) vs {other.get('hardware', {}).get('model', 'Baseline')} ({other.get('score')}/100) -> {sign}{diff} pts")
            except Exception as exc:
                lines.append(f"Compare:         Failed to read {args[idx + 1]} ({exc})")
    if "--price" in args:
        idx = args.index("--price")
        if idx + 1 < len(args):
            try:
                asking = float(args[idx + 1])
                deduct = 150 if (bat.get("health_pct") is not None and bat.get("health_pct") < 80) else 0
                fair = max(0, round(asking - deduct, 2))
                lines.append(f"Price Check:     Asking {asking} -> Suggested offer: {fair} (battery deduction: {deduct})")
            except ValueError:
                pass
    lines.append(f"Score:           {B}{score}/100{RST}  [{v_col}{verdict}{RST}]")
    if warnings:
        lines.append(f"{R}Warnings:        " + "; ".join(warnings) + RST)
    lines.append("Tip:             Run 'maccheck --manual' for commands & scoring guide, or 'maccheck --update' to upgrade.")
    report = "\n".join(lines) + "\n"
    print(report)
    if save_report:
        clean = re.sub(r"\033\[[0-9;]*m", "", report)
        with open("maccheck-report.txt", "w") as f:
            f.write(clean)
        print("Saved to maccheck-report.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
