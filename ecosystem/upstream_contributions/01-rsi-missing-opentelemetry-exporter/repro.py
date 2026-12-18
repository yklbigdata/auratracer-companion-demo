#!/usr/bin/env python3
# Copyright 2026 AuraTracer Companion contributors
# SPDX-License-Identifier: Apache-2.0
"""Upstream repro #1: openjiuwen.rsi fails to import due to undeclared exporter.

Run with the project virtualenv:
    .venv/Scripts/python.exe ecosystem/upstream_contributions/01-rsi-missing-opentelemetry-exporter/repro.py
"""

from __future__ import annotations

import importlib.metadata as md
import subprocess
import sys


def main() -> int:
    print("== AuraTracer Companion upstream repro #1 ==")
    print("title: import openjiuwen.rsi raises ModuleNotFoundError for opentelemetry.exporter")
    print(f"python: {sys.executable}")
    try:
        print(f"openjiuwen version: {md.version('openjiuwen')}")
    except md.PackageNotFoundError as exc:
        print(f"openjiuwen not installed: {exc}")
        return 2

    # Show that exporter packages are gated behind the optional observability extra.
    declared = md.requires("openjiuwen") or []
    for name in (
        "opentelemetry-exporter-otlp-proto-common",
        "opentelemetry-exporter-otlp-proto-grpc",
        "opentelemetry-exporter-otlp-proto-http",
    ):
        matches = [r for r in declared if name in r]
        print(f"declared dependency {name}: {matches or 'NOT DECLARED'}")
        try:
            print(f"  installed version: {md.version(name)}")
        except md.PackageNotFoundError:
            print("  installed: NO")

    code = "import openjiuwen.rsi"
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )
    print(f"command: python -c \"{code}\"")
    print(f"returncode: {proc.returncode}")
    stderr_lines = proc.stderr.strip().splitlines()
    print("stderr tail:")
    for line in stderr_lines[-5:]:
        print("  " + line)

    reproduced = (
        proc.returncode != 0
        and "No module named 'opentelemetry.exporter'" in proc.stderr
    )
    print(f"expected_error: ModuleNotFoundError: No module named 'opentelemetry.exporter'")
    print(f"REPRODUCED: {reproduced}")
    return 0 if reproduced else 1


if __name__ == "__main__":
    raise SystemExit(main())
