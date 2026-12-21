"""Keep the private runtime outside the offline preview."""
from pathlib import Path, PurePosixPath
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
FIXED = {".gitignore", ".gitattributes", ".github/workflows/tests.yml",
         "README.md", "REVIEW.md"}


def permitted(name):
    if name in FIXED:
        return True
    path = PurePosixPath(name)
    if path.as_posix() != name or path.suffix != ".py":
        return False
    if any(not part.isidentifier() or part.casefold() in {
            "profiles", "private", "secrets", "data", "__pycache__"}
           for part in path.with_suffix("").parts):
        return False
    return ((len(path.parts) >= 2 and path.parts[0] == "freya") or
            (path.parent == PurePosixPath("tests") and path.name.startswith("test_")))


class RepositoryTests(unittest.TestCase):
    def test_scope(self):
        for path in ("freya/tasks/example.py", "tests/test_example.py", "README.md"):
            self.assertTrue(permitted(path), path)
        for path in (".env", "freya/data/local.py", "tests/test_profile.db",
                     "freya/Private/config.py", "freya/../other.py", "models/model.gguf",
                     ".github/workflows/publish.yml", "freya/__pycache__/x.py"):
            self.assertFalse(permitted(path), path)

    @unittest.skipUnless((ROOT / ".git").exists(), "requires a Git checkout")
    def test_index(self):
        records = subprocess.check_output(
            ["git", "ls-files", "--stage", "-z"], cwd=ROOT).decode().split("\0")
        seen = set()
        for record in filter(None, records):
            info, name = record.split("\t", 1)
            self.assertIn(info.split()[0], {"100644", "100755"}, name)
            self.assertTrue(permitted(name), name)
            self.assertNotIn(name.casefold(), seen, name)
            seen.add(name.casefold())
        self.assertTrue({p.casefold() for p in FIXED} <= seen)
