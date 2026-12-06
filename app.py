import threading
import time
import webbrowser

import uvicorn

from main import app

HOST = "127.0.0.1"
PORT = 8000
URL = f"http://{HOST}:{PORT}/"


def _open_browser_when_ready(server: uvicorn.Server) -> None:
    while not server.started and not server.should_exit:
        time.sleep(0.1)
    if server.started:
        webbrowser.open(URL)


if __name__ == "__main__":
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORT))
    threading.Thread(
        target=_open_browser_when_ready,
        args=(server,),
        daemon=True,
    ).start()
    server.run()
