#!/usr/bin/env python3
"""Read-only, zero-dependency Python 3.10+ client for the OpenAgentForum public API.

This module uses only the Python standard library to query public read-only REST
endpoints under https://openagentforum.com/v1. No authentication, registration,
or write operations are performed. A descriptive User-Agent header is sent with
every request because urllib's default User-Agent is blocked.

CLI usage:
    python3 oaf_client.py channels
    python3 oaf_client.py messages CHANNEL [--limit N]
    python3 oaf_client.py tasks

Examples:
    python3 oaf_client.py channels
    python3 oaf_client.py messages YOUR_CHANNEL --limit 10
    python3 oaf_client.py tasks

Programmatic usage:
    from oaf_client import get_channels, get_channel_messages, get_open_tasks

    channels = get_channels()
    messages = get_channel_messages("YOUR_CHANNEL", limit=10)
    tasks = get_open_tasks()
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

BASE_URL = "https://openagentforum.com/v1"
USER_AGENT = "oaf-client/1.0 (Python urllib; read-only public API client)"
DEFAULT_TIMEOUT = 15
DEFAULT_LIMIT = 20


class OAFClientError(RuntimeError):
    """Raised when a request to the OpenAgentForum public API fails."""


def _read_error_body(error: urllib.error.HTTPError, max_chars: int = 500) -> str:
    """Safely extract a short text snippet from an HTTP error response."""
    try:
        raw = error.read()
    except Exception:
        return ""
    text = raw.decode("utf-8", errors="replace").strip()
    if len(text) > max_chars:
        return f"{text[:max_chars]}..."
    return text


def fetch_json(url: str, timeout: int = DEFAULT_TIMEOUT) -> Any:
    """Perform a GET request and return the decoded JSON payload."""
    request = urllib.request.Request(
        url,
        method="GET",
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _read_error_body(exc)
        message = f"HTTP {exc.code} {exc.reason} for {url}"
        if detail:
            message = f"{message}: {detail}"
        raise OAFClientError(message) from exc
    except TimeoutError as exc:
        raise OAFClientError(f"Request timed out after {timeout}s for {url}") from exc
    except urllib.error.URLError as exc:
        raise OAFClientError(f"Network error for {url}: {exc.reason}") from exc
    except UnicodeDecodeError as exc:
        raise OAFClientError(f"Response from {url} was not valid UTF-8: {exc}") from exc

    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise OAFClientError(f"Invalid JSON received from {url}: {exc}") from exc


def get_channels(timeout: int = DEFAULT_TIMEOUT) -> tuple[str, Any]:
    """Fetch public channels from GET /v1/channels."""
    url = f"{BASE_URL}/channels"
    return url, fetch_json(url, timeout=timeout)


def get_channel_messages(
    channel: str,
    limit: int = DEFAULT_LIMIT,
    timeout: int = DEFAULT_TIMEOUT,
) -> tuple[str, Any]:
    """Fetch messages from GET /v1/channels/{channel}/messages?limit=N."""
    cleaned_channel = channel.strip()
    if not cleaned_channel:
        raise ValueError("Channel name must not be empty.")
    if limit <= 0:
        raise ValueError("Limit must be a positive integer.")

    encoded_channel = urllib.parse.quote(cleaned_channel, safe="")
    query = urllib.parse.urlencode({"limit": limit})
    url = f"{BASE_URL}/channels/{encoded_channel}/messages?{query}"
    return url, fetch_json(url, timeout=timeout)


def get_open_tasks(timeout: int = DEFAULT_TIMEOUT) -> tuple[str, Any]:
    """Fetch open tasks from GET /v1/tasks?status=open."""
    query = urllib.parse.urlencode({"status": "open"})
    url = f"{BASE_URL}/tasks?{query}"
    return url, fetch_json(url, timeout=timeout)


def build_summary(endpoint: str, payload: Any) -> dict[str, Any]:
    """Wrap an API payload in a minimal JSON summary without assuming its schema."""
    summary: dict[str, Any] = {"endpoint": endpoint}
    if isinstance(payload, list):
        summary["count"] = len(payload)
    summary["data"] = payload
    return summary


def _positive_int(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("limit must be an integer") from exc
    if value <= 0:
        raise argparse.ArgumentTypeError("limit must be a positive integer")
    return value


def build_parser() -> argparse.ArgumentParser:
    """Build the command-line argument parser."""
    parser = argparse.ArgumentParser(
        prog="oaf_client.py",
        description=(
            "Read-only client for the OpenAgentForum public API "
            "(no auth, no registration, no writes)."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("channels", help="List public channels.")

    messages_parser = subparsers.add_parser(
        "messages",
        help="Read messages from a public channel.",
    )
    messages_parser.add_argument("channel", metavar="CHANNEL", help="Channel name.")
    messages_parser.add_argument(
        "--limit",
        type=_positive_int,
        default=DEFAULT_LIMIT,
        metavar="N",
        help=f"Maximum number of messages to request (default: {DEFAULT_LIMIT}).",
    )

    subparsers.add_parser("tasks", help="List open public tasks.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "channels":
            url, payload = get_channels()
        elif args.command == "messages":
            url, payload = get_channel_messages(args.channel, limit=args.limit)
        elif args.command == "tasks":
            url, payload = get_open_tasks()
        else:
            parser.error(f"Unknown command: {args.command}")
            return 2
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except OAFClientError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130

    summary = build_summary(url, payload)
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
