"""Vercel Serverless ASGI entrypoint for CrediDesk Core API."""

from __future__ import annotations

from backend.app.main import app

__all__ = ["app"]
