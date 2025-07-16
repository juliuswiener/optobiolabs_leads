#!/usr/bin/env python3
"""
Module entry point for the Research Pipeline CLI.

This file enables the CLI to be run as a module using:
    python -m src.app

It simply imports and runs the main CLI application.
"""

from .main import main

if __name__ == "__main__":
    main()
