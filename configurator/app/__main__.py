"""The container's command: python -m app. uvicorn with the app's own log format (YYYY-MM-DD HH:MM:SS LEVEL, UTC)."""

import uvicorn

from app.logging_setup import uvicorn_log_config

if __name__ == "__main__":
    # LAN only, no proxy in front: client addresses are taken as they come.
    uvicorn.run("app.main:app_from_env", factory=True, host="0.0.0.0", port=8000, log_config=uvicorn_log_config(),
                proxy_headers=False)
