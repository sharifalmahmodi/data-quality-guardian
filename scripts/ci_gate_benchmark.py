"""Reproducible rules-gate benchmark; writes docs/ci-gate.json.

Legacy column measured live on unmodified 0.4.0 (27 Dec 2026): `gate`
was an invalid choice (exit 2), and the weakened rules file flipped a
200-row CSV check from exit 1 (5 violations) to exit 0 ("All custom
rules passed") with no warning.
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "examples" / "ci-gate"


def run(*args):
    proc = subprocess.run([sys.executable, "-m", "dqguard", *args],
                          capture_output=True, text=True, cwd=ROOT)
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def main():
    cases = {}
    cases["identical"] = run("gate", "--baseline", str(FIX / "baseline.yaml"),
                             "--candidate", str(FIX / "identical.yaml"))
    cases["regressed"] = run("gate", "--baseline", str(FIX / "baseline.yaml"),
                             "--candidate", str(FIX / "regressed.yaml"))
    cases["regressed_allowed"] = run(
        "gate", "--baseline", str(FIX / "baseline.yaml"),
        "--candidate", str(FIX / "regressed.yaml"), "--allow-weakening")
    cases["strengthened"] = run("gate", "--baseline",
                                str(FIX / "regressed.yaml"),
                                "--candidate", str(FIX / "baseline.yaml"))
    cases["missing_file"] = run("gate", "--baseline", "nope.yaml",
                                "--candidate", str(FIX / "baseline.yaml"))
    bad = FIX / "_bad.yaml"
    bad.write_text("columns:\n  sales: {notnull: true}\n")
    try:
        cases["invalid_rules"] = run("gate", "--baseline",
                                     str(FIX / "baseline.yaml"),
                                     "--candidate", str(bad))
    finally:
        bad.unlink()
    report = {
        "legacy_0.4.0": {
            "gate_command": "invalid choice, exit 2",
            "weakened_rules_check": "exit 1 (5 violations) -> exit 0, "
                                    "silently, same 200-row CSV"},
        "cases": {k: {"exit": v[0], "output": v[1]}
                  for k, v in cases.items()},
        "expected_exits": {"identical": 0, "regressed": 1,
                           "regressed_allowed": 0, "strengthened": 0,
                           "missing_file": 2, "invalid_rules": 2},
    }
    assert all(cases[k][0] == v for k, v in report["expected_exits"].items())
    (ROOT / "docs" / "ci-gate.json").write_text(
        json.dumps(report, indent=2) + "\n")
    for name, (code, out) in cases.items():
        print(f"{name}: exit {code}")
    print(cases["regressed"][1])


if __name__ == "__main__":
    main()
