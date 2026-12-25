"""Allow running the package via ``python -m apple_music_organizer``."""

from apple_music_organizer.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
