import os

from app import create_app

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    # debug mode can run code from the browser, so it's opt-in and for local use only
    debug = os.environ.get("DEBUG") == "1"
    create_app().run(host="127.0.0.1", port=port, debug=debug)
