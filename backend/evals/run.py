"""Measure the configured model on code with known defects.

Run with: uv run python -m evals.run [Python] [TypeScript] [--show]
"""

import asyncio
import sys
import time

from evals.cases import BUG, CASES
from prism.ai.review import review_section, sections
from prism.analysis.source import SourceFile
from prism.core.config import get_settings
from prism.github.client import create_http_client
from prism.jobs.worker import create_model


def as_file(name: str, language: str, text: str) -> tuple[SourceFile, set[int]]:
    marked = text.strip("\n").split("\n")
    lines = [line.removesuffix(BUG) for line in marked]
    bugs = {number for number, line in enumerate(marked, 1) if line.endswith(BUG)}
    added = frozenset(range(1, len(lines) + 1))
    return SourceFile(name, language, "\n".join(lines), lines, added), bugs


async def main(show: bool) -> None:
    wanted = [name for name in CASES if name in sys.argv] or list(CASES)
    async with create_http_client() as http:
        model = create_model(http, get_settings())
        if model is None:
            raise SystemExit("PRISM_AI_PROVIDER is none.")
        print("model:", model.name)
        for language in wanted:
            cases = CASES[language]
            started = time.perf_counter()
            caught: list[str] = []
            missed: list[str] = []
            alarms: list[str] = []
            clean = clean_ok = dropped = invalid = 0
            for name, text in cases.items():
                case_started = time.perf_counter()
                file, bugs = as_file(name, language, text)
                found = []
                for section in sections(file):
                    review = await review_section(model, file, section)
                    found += review.findings
                    dropped += review.dropped
                    invalid += review.invalid_answer
                hits = [f for f in found if bugs & set(range(f.start_line, f.end_line + 1))]
                wrong = [f for f in found if f not in hits]
                alarms += [name] * len(wrong)
                if bugs:
                    (caught if hits else missed).append(name)
                else:
                    clean += 1
                    clean_ok += not found
                if show:
                    print(f"  {time.perf_counter() - case_started:5.1f} s {name}", flush=True)
                    for finding in found:
                        verdict = "hit  " if finding in hits else "ALARM"
                        print(f"          {verdict} line {finding.start_line}: {finding.title}")
            seconds = time.perf_counter() - started
            print(f"{language}: {len(cases)} cases in {seconds:.0f} s")
            # A hit means the right lines. Read the titles with --show to judge the reasons.
            print(f"  caught {len(caught)} of {len(caught) + len(missed)}; missed: {missed}")
            print(f"  clean files left alone: {clean_ok} of {clean}")
            print(f"  findings at other lines: {len(alarms)} in {sorted(set(alarms))}")
            print(f"  claims dropped by checks: {dropped}; unusable answers: {invalid}")


if __name__ == "__main__":
    asyncio.run(main("--show" in sys.argv))
