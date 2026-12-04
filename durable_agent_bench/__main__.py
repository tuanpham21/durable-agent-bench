"""Entrypoint for `python -m durable_agent_bench`."""

from .benchmark import main

if __name__ == "__main__":
    raise SystemExit(main())
