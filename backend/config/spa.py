"""Serve the built React SPA for all non-API routes (same-origin)."""

import mimetypes
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, HttpRequest, HttpResponse, HttpResponseBase


def spa_index(request: HttpRequest, path: str = "") -> HttpResponseBase:
    dist_dir: Path = settings.SPA_DIST_DIR

    # Serve existing static asset from dist/ if requested directly (e.g. /assets/* or /favicon.svg)
    if path:
        candidate = (dist_dir / path).resolve()
        if candidate.is_file() and dist_dir.resolve() in candidate.parents:
            content_type, _ = mimetypes.guess_type(str(candidate))
            return FileResponse(
                candidate.open("rb"),
                content_type=content_type or "application/octet-stream",
            )

    index_file = dist_dir / "index.html"
    if not index_file.is_file():
        if request.path.startswith("/api/"):
            raise Http404("Not found")
        return HttpResponse(
            "<!doctype html><html><body><h1>Fjellbo</h1>"
            "<p>Frontend bundle not built yet. Run <code>just build-frontend</code> "
            "or use the Vite dev server.</p>"
            "</body></html>",
            content_type="text/html; charset=utf-8",
            status=200,
        )
    return HttpResponse(index_file.read_bytes(), content_type="text/html; charset=utf-8")
