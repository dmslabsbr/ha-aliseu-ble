"""Allow running the CLI with `python3 -m aliseu_cli`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
