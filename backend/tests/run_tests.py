"""Standalone runner executing all test_*.py functions using stdlib asyncio (works with or without pytest)."""
from __future__ import annotations

import asyncio
import importlib
import inspect
import pkgutil
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.conftest import create_test_client, create_test_session  # noqa: E402


async def _run_all() -> int:
    passed = 0
    failed = 0
    tests_dir = Path(__file__).resolve().parent

    for mod_info in sorted(pkgutil.iter_modules([str(tests_dir)]), key=lambda m: m.name):
        if not mod_info.name.startswith("test_"):
            continue
        mod = importlib.import_module(f"tests.{mod_info.name}")
        for name, fn in inspect.getmembers(mod, inspect.isfunction):
            if not name.startswith("test_"):
                continue
            sig = inspect.signature(fn)
            params = list(sig.parameters.keys())
            try:
                if not params:
                    if inspect.iscoroutinefunction(fn):
                        await fn()
                    else:
                        fn()
                elif params == ["db_session"]:
                    async with create_test_session() as session:
                        await fn(session)
                elif params == ["client"]:
                    async with create_test_session() as session:
                        async with create_test_client(session) as ac:
                            await fn(ac)
                elif set(params) == {"client", "db_session"}:
                    async with create_test_session() as session:
                        async with create_test_client(session) as ac:
                            kwargs = {"client": ac, "db_session": session}
                            await fn(**kwargs)
                else:
                    raise RuntimeError(f"Unsupported test fixture signature: {name}{sig}")
                print(f"PASS  {mod_info.name}::{name}")
                passed += 1
            except Exception:
                print(f"FAIL  {mod_info.name}::{name}")
                traceback.print_exc()
                failed += 1

    print(f"\nSummary: {passed} passed, {failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_run_all()))
