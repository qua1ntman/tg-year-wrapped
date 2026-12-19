"""Allow running as `python -m tg_wrapped`."""

from tg_wrapped.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
