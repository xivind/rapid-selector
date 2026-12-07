"""One password: a signed session cookie for the page, the same password as a bearer token for the API."""

import asyncio
import hmac
import time

from fastapi import FastAPI, Form, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from starlette.middleware.sessions import SessionMiddleware

from app.settings import Settings
from app.web.templating import templates

SESSION_HOURS = 12


class LoginRequired(Exception):
    pass


class WrongBearer(Exception):
    pass


def _matches(request: Request, given: str) -> bool:
    return hmac.compare_digest(given.encode(), request.app.state.settings.password.encode())


def require_session(request: Request) -> None:
    if not request.session.get("user"):
        raise LoginRequired()
    # Starlette re-signs the cookie only when the session changes: this renews its 12 hours on every request.
    request.session["seen"] = int(time.time())


def require_bearer(request: Request) -> None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not _matches(request, token):
        raise WrongBearer()


def install(app: FastAPI, settings: Settings) -> None:
    # The cookie is signed with a timestamp that the server checks (max_age) and renews on every response.
    app.add_middleware(SessionMiddleware, secret_key=settings.secret_key, session_cookie="rapidselector_session",
                       max_age=SESSION_HOURS * 3600, same_site="strict", https_only=False)

    @app.exception_handler(LoginRequired)
    async def login_required(request: Request, exc: LoginRequired) -> Response:
        if request.headers.get("hx-request"):  # a fragment: htmx must load the login page, not swap it in
            return Response(status_code=200, headers={"HX-Redirect": "/login"})
        return RedirectResponse("/login", status_code=303)

    @app.exception_handler(WrongBearer)
    async def wrong_bearer(request: Request, exc: WrongBearer) -> Response:
        return JSONResponse({"error": "Wrong or missing password."}, status_code=401)

    @app.get("/login")
    def login_page(request: Request) -> Response:
        return templates.TemplateResponse(request, "login.html", {"failed": False})

    @app.post("/login")
    async def login(request: Request, password: str = Form("")) -> Response:
        if not _matches(request, password):
            await asyncio.sleep(1)  # slows guessing; one owner, so no lockout
            return templates.TemplateResponse(request, "login.html", {"failed": True}, status_code=401)
        request.session["user"] = "owner"
        return RedirectResponse("/", status_code=303)

    @app.post("/logout")
    def logout(request: Request) -> Response:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
