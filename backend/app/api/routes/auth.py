"""Single-owner session endpoints."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from backend.app.core.auth import COOKIE_NAME
from backend.app.core.logging import get_logger

router = APIRouter(prefix="/auth", tags=["auth"])
logger = get_logger("driftlens.auth")


class LoginRequest(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response) -> dict[str, str]:
    auth = request.app.state.auth
    client_ip = request.client.host if request.client else "unknown"
    if not auth.allow_login(client_ip):
        request.app.state.metrics.authentication("rate_limited")
        logger.warning("Login rate limited")
        raise HTTPException(status_code=429, detail="Too many login attempts")
    if (
        not payload.username
        or not payload.password
        or len(payload.username) > 128
        or len(payload.password) > 1024
    ):
        request.app.state.metrics.authentication("failure")
        logger.warning("Login failed")
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = auth.authenticate(payload.username, payload.password, request.cookies.get(COOKIE_NAME))
    if token is None:
        request.app.state.metrics.authentication("failure")
        logger.warning("Login failed")
        raise HTTPException(status_code=401, detail="Invalid credentials")
    logger.info("Login succeeded")
    request.app.state.metrics.authentication("success")
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=auth.settings.session_ttl_seconds,
        httponly=True,
        secure=auth.settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    response.headers["Cache-Control"] = "no-store"
    return {"status": "authenticated"}


@router.get("/session")
def get_session(request: Request, response: Response) -> dict[str, str]:
    session = request.state.owner_session
    response.headers["Cache-Control"] = "no-store"
    return {"status": "authenticated", "csrf_token": session.csrf_token}


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response) -> None:
    request.app.state.auth.logout(request.cookies.get(COOKIE_NAME))
    logger.info("Logout succeeded")
    response.delete_cookie(
        COOKIE_NAME, path="/", secure=request.app.state.auth.settings.cookie_secure
    )
