"""Thin compatibility wrapper so ``python main.py <command>`` works alongside ``amo``."""

from apple_music_organizer.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
