"""Monetly – Start."""
import os
import sys

if __name__ == "__main__":
    if sys.platform == "darwin" and os.path.exists("/etc/ssl/cert.pem"):    # Zertifikate für das gebaute Mac-Programm
        os.environ.setdefault("SSL_CERT_FILE", "/etc/ssl/cert.pem")
    if len(sys.argv) == 3 and sys.argv[1] == "--bautest":       # nur für den automatischen Bau
        from app.bautest import lauf
        sys.exit(lauf(sys.argv[2]))
    if len(sys.argv) == 3 and sys.argv[1] == "--kitest":
        from app.bautest import ki_lauf
        sys.exit(ki_lauf(sys.argv[2]))
    from app.main_window import run
    sys.exit(run())
