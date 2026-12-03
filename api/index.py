"""Vercel Python serverless entrypoint exposing the FastAPI application."""

from src.web import app

__all__ = ["app"]
