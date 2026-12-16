"""Check precompiled imports as the runtime user without starting Django."""

import os
import sys
import sysconfig
import tempfile
from importlib.machinery import SourceFileLoader
from importlib.util import cache_from_source, source_hash
from pathlib import Path


def main() -> None:
    assert os.geteuid() != 0 and sys.dont_write_bytecode
    for root in (Path("/app/apps"), Path("/app/config")):
        sources = list(root.rglob("*.py"))
        assert sources, root
        for path in sources:
            cache_file = Path(cache_from_source(str(path)))
            assert cache_file.stat().st_uid == os.geteuid(), cache_file
            with cache_file.open("rb") as stream:
                header = stream.read(16)
            assert int.from_bytes(header[4:8], "little") == 3, path
            assert header[8:] == source_hash(path.read_bytes()), path
        sys.stdout.write(f"Verified {len(sources)} caches in {root}\n")

    compiled = []

    def audit(event, args):
        if event == "compile":
            compiled.append(args[1])

    sys.addaudithook(audit)
    dependencies = Path(sysconfig.get_path("purelib"))
    for name, source in (
        ("django", dependencies / "django/__init__.py"),
        ("config.wsgi", Path("/app/config/wsgi.py")),
        ("apps.core.health", Path("/app/apps/core/health.py")),
    ):
        compiled.clear()
        code = SourceFileLoader(name, str(source)).get_code(name)
        assert code is not None and not compiled, (name, compiled)
        sys.stdout.write(f"Loaded cached bytecode for {name}\n")

    # Simulate an incremental deployment with unchanged size and mtime.
    original = Path("/app/config/wsgi.py")
    with tempfile.TemporaryDirectory() as directory:
        copy = Path(directory) / original.name
        cache = Path(cache_from_source(str(copy)))
        cache.parent.mkdir()
        old_bytes = Path(cache_from_source(str(original))).read_bytes()
        cache.write_bytes(old_bytes)
        copy.write_bytes(b"pass".ljust(original.stat().st_size))
        os.utime(copy, ns=(original.stat().st_atime_ns, original.stat().st_mtime_ns))
        compiled.clear()
        updated = SourceFileLoader("config.wsgi", str(copy)).get_code("config.wsgi")
        assert updated is not None and not updated.co_names and compiled
        assert cache.read_bytes() == old_bytes


if __name__ == "__main__":
    main()
