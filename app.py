"""Development entry point.

Run the application locally with::

    python app.py

and open http://127.0.0.1:5000 in a browser.

The Flask application factory lives in ``app/__init__.py``; this file only wires
it to a development server.  For any other environment use a production WSGI
server, for example::

    waitress-serve --listen=127.0.0.1:5000 app:create_app
"""

from __future__ import annotations

import os

from app import create_app

app = create_app()


if __name__ == "__main__":
    host = os.environ.get("IR_HOST", "127.0.0.1")
    port = int(os.environ.get("IR_PORT", "5000"))
    debug = os.environ.get("IR_DEBUG", "1") == "1"

    print("=" * 68)
    print("  Invoice Reconciliation and Payment Audit System")
    print(f"  Running on http://{host}:{port}  (debug={debug})")
    print("  Press CTRL+C to stop.")
    print("=" * 68)
    # ``use_reloader`` is disabled so that the printed banner is not duplicated
    # and so that session workspace files are not locked on Windows.
    app.run(host=host, port=port, debug=debug, use_reloader=False)
