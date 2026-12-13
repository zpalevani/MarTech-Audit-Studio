"""Start the application: .venv\\Scripts\\python.exe -m audit_app"""

import argparse
import os
import sys

from audit_app.quota import Quota, load_config
from audit_app.server import HOST, AppServer
from live_scanner.profiles import remove_leftovers
from web.build import build


def main():
    parser = argparse.ArgumentParser(prog="python -m audit_app",
                                     description="Analyze public marketing technology signals on a website.")
    parser.add_argument("--port", type=int, default=8787)
    arguments = parser.parse_args()

    remove_leftovers()  # browser profiles left behind if an earlier run was killed
    site_folder = build()
    chosen_key = os.environ.get("AUDIT_ACCESS_KEY")
    if chosen_key and len(chosen_key) < 24:
        print("AUDIT_ACCESS_KEY must be at least 24 characters.")
        return 2
    try:
        config = load_config()
    except ValueError as problem:
        print(f"Settings refused: {problem}")
        return 2
    with AppServer(arguments.port, site_folder, chosen_key, Quota(config)) as server:
        address = f"http://{HOST}:{server.server_port}/"
        # A key you set yourself is never printed. A generated one lasts until you stop.
        print(f"Open {address}" + ("" if chosen_key else f"#key={server.access_key}"))
        print("Press Ctrl+C to stop.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
