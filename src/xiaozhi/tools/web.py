"""Mở trình duyệt web (Windows / Android / Linux)."""

from __future__ import annotations

import logging
import re
import webbrowser
from typing import Any

from xiaozhi.tools.registry import ToolError, ToolRegistry, schema_object

log = logging.getLogger(__name__)

_URL_OK = re.compile(r"^(https?://|www\.)", re.I)


def normalize_url(raw: str) -> str:
    url = str(raw).strip()
    if not url:
        raise ToolError("URL rỗng")
    if url.startswith("www."):
        url = "https://" + url
    if not _URL_OK.match(url):
        raise ToolError(f"Chỉ chấp nhận http/https, nhận được: {raw!r}")
    if ".." in url or " " in url:
        raise ToolError(f"URL không hợp lệ: {raw!r}")
    return url


def open_url(args: dict[str, Any], dry_run: bool = False) -> str:
    url = normalize_url(str(args.get("url", "")))
    if dry_run:
        return f"[dry_run] sẽ mở {url}"
    webbrowser.open(url)
    log.info("Đã mở %s", url)
    return f"Đã mở {url} trong trình duyệt"


def register(registry: ToolRegistry, dry_run: bool = False) -> None:
    registry.register(
        name="open_url",
        description="Mở một trang web trong trình duyệt mặc định",
        parameters=schema_object(
            {"url": {"type": "string", "description": "Địa chỉ web, vd https://google.com"}}
        ),
        handler=lambda args: open_url(args, dry_run=dry_run),
        required=("url",),
    )
