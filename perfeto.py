#!/usr/bin/env python3
"""
Perfeto CLI entrypoint when run as: python perfeto.py
The main implementation lives in the perfeto package (perfeto/core.py, perfeto/cli.py).
Use: python -m perfeto or the 'perfeto' command (if installed) for the same CLI.
"""
from perfeto.cli import main

if __name__ == "__main__":
    main()
