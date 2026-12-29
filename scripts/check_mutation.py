"""Run mutmut on pricing & refunds and enforce >= 80% mutation score (Phase 1 gate)."""

from __future__ import annotations

import subprocess
import sys

MIN_MUTATION_SCORE = 80.0


def main() -> int:
    run = subprocess.run(["mutmut", "run"], check=False)
    print(f"mutmut run exited with code {run.returncode}")

    res = subprocess.run(
        ["mutmut", "results", "--all", "true"],
        check=True,
        capture_output=True,
        text=True,
    )
    lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]
    killed = 0
    survived = 0
    other = 0

    for line in lines:
        lower = line.lower()
        if ": killed" in lower or "killed" in lower.split()[-1:]:
            killed += 1
        elif ": survived" in lower or "survived" in lower.split()[-1:]:
            survived += 1
        elif ":" in line:
            other += 1

    total = killed + survived + other
    if total == 0:
        print("ERROR: mutmut produced 0 mutants. Output was:", file=sys.stderr)
        print(res.stdout, file=sys.stderr)
        return 1

    score = (killed / total) * 100.0
    print(
        f"Mutation results: killed={killed}, survived={survived}, other={other}, "
        f"total={total}, score={score:.2f}% (minimum {MIN_MUTATION_SCORE:.0f}%)"
    )
    if survived > 0:
        print("Surviving mutants:")
        for line in lines:
            if "survived" in line.lower():
                print(f"  {line}")

    if score < MIN_MUTATION_SCORE:
        print(
            f"FAIL: Mutation score {score:.2f}% is below {MIN_MUTATION_SCORE:.0f}%.",
            file=sys.stderr,
        )
        return 1

    print("PASS: Mutation score meets Phase 1 gate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
