"""Monetly – Start."""
import sys

if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--bautest":       # nur für den automatischen Bau
        from app.bautest import lauf
        sys.exit(lauf(sys.argv[2]))
    from app.main_window import run
    sys.exit(run())
