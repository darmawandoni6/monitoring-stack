#!/usr/bin/env python3
"""Validasi targets/*.json dan alerts.yml.

Dipakai CI (.github/workflows/validate-targets.yml) dan bisa dijalankan lokal:

    python3 scripts/validate-targets.py

Exit code 1 bila ada pelanggaran, dengan daftar kesalahan.
"""
import glob
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TARGETS = ROOT / "targets"
ENVS = {"dev", "staging", "prod"}
TIERS = {"fast", "normal", "slow"}
HOSTPORT = re.compile(r"^[A-Za-z0-9._-]+:\d{1,5}$")


def fail(errors, msg):
    errors.append(msg)


def main() -> int:
    errors: list[str] = []

    files = sorted(TARGETS.glob("*.json"))
    if not files:
        fail(errors, "targets/: tidak ada file *.json")

    for path in files:
        rel = path.relative_to(ROOT)
        try:
            data = json.loads(path.read_text())
        except json.JSONDecodeError as e:
            fail(errors, f"{rel}: JSON tidak valid ({e})")
            continue

        if not isinstance(data, list) or not data:
            fail(errors, f"{rel}: harus array tidak kosong")
            continue

        for i, group in enumerate(data):
            where = f"{rel}[{i}]"
            targets = group.get("targets")
            if not isinstance(targets, list) or not targets:
                fail(errors, f"{where}: 'targets' harus array tidak kosong")
            else:
                for t in targets:
                    if not isinstance(t, str) or not HOSTPORT.match(t):
                        fail(errors, f"{where}: target '{t}' bukan host:port")

            labels = group.get("labels", {})
            if not isinstance(labels, dict):
                fail(errors, f"{where}: 'labels' harus object")
                continue

            service = labels.get("service")
            if not service or not isinstance(service, str):
                fail(errors, f"{where}: labels.service wajib diisi")

            env = labels.get("env", "dev")
            if env not in ENVS:
                fail(errors, f"{where}: labels.env '{env}' harus salah satu {sorted(ENVS)}")

            tier = labels.get("latency_tier", "normal")
            if tier not in TIERS:
                fail(errors, f"{where}: labels.latency_tier '{tier}' harus salah satu {sorted(TIERS)}")

    if errors:
        print(f"{len(errors)} masalah ditemukan:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    print(f"targets OK: {len(files)} file")
    return 0


if __name__ == "__main__":
    sys.exit(main())
