"""Run the trajectory tests, skipping those whose git-ignored data is absent (CI's clean checkout).

A test is skipped only when its error names a file that is both missing and git-ignored;
everything else fails as usual. With the data present this is plain unittest discovery.
"""
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


def absent_local_data(error: BaseException) -> str | None:
    named = [getattr(error, "filename", None), *re.findall(r"No such file or directory: '([^']+)'", str(error)),
             *re.findall(r"Missing or altered discovery archive: (\S+)", str(error))]
    for name in filter(None, named):
        path = Path(str(name))
        # Some tests copy the data into a temporary folder first: judge the repository file.
        if "events" in path.parts and not path.is_relative_to(ROOT):
            path = ROOT / "data/trajectories/historical" / Path(*path.parts[path.parts.index("events"):])
        path = path if path.is_absolute() else ROOT / path
        if not path.exists() and subprocess.run(["git", "check-ignore", "-q", str(path)], cwd=ROOT).returncode == 0:
            return str(path.relative_to(ROOT))
    return None


class Result(unittest.TextTestResult):
    def addError(self, test, err):
        missing = absent_local_data(err[1])
        if missing:
            self.addSkip(test, f"needs git-ignored {missing}")
        else:
            super().addError(test, err)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests/trajectories"))
    outcome = unittest.TextTestRunner(resultclass=Result, verbosity=2).run(suite)
    sys.exit(not outcome.wasSuccessful())
