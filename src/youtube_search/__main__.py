"""
Entry point for running youtube_search as a module.

Usage:
    python -m youtube_search "fix bike chain"
    python -m youtube_search --help
"""

from youtube_search.cli import app

if __name__ == "__main__":
    app()
