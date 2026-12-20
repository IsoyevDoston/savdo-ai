#!/usr/bin/env python3
"""One-command Telegram QR refresh for Savdo AI.

Fetches TELEGRAM_API_ID / TELEGRAM_API_HASH from Railway variables
internally (values are never printed, logged, or written to files),
then runs scripts/telegram_login.py in QR mode.

Usage:
    python3 scripts/refresh_telegram_qr.py            # generate QR + wait for scan
    python3 scripts/refresh_telegram_qr.py --check-only

Expiry note: a Telegram QR login token is short-lived. The PNG is
only useful while this command is running and until --timeout
(default 300s) passes. If David is not ready to scan, stop and
rerun this same command later for a fresh QR.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.request

sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response  # noqa: E402

HOST = "backboard.railway.app"
URL = f"https://{HOST}/graphql/v2"
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_PROJECT_ID = os.environ.get("RAILWAY_PROJECT_ID", "69c4f6b8-77bb-4bd6-8649-61c32479c965")
DEFAULT_SERVICE_ID = os.environ.get("RAILWAY_SERVICE_ID", "5d2f8649-93af-42a5-8d56-ece16129dd0b")
DEFAULT_QR_OUT = os.path.expanduser("~/workspace/your_files/telegram-qr.png")

EXIT_OK = 0
EXIT_BLOCKED = 3
EXIT_API = 4


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):  # noqa: D102
        raise RuntimeError("redirect refused, verify the endpoint")


def _gql(query: str, variables: dict | None = None) -> dict:
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    req = urllib.request.Request(
        URL,
        data=body,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/126.0 Safari/537.36",
            "Accept": "application/json",
        },
        method="POST",
    )
    add_surrogate_to_request(req, "custom.railway", allowed_hosts=[HOST])
    with urllib.request.build_opener(_NoRedirect()).open(req, timeout=60) as resp:
        out = read_json_response(resp)
    if out.get("errors"):
        # Error payloads from Railway do not contain variable values.
        raise RuntimeError("Railway GraphQL error: " + json.dumps(out["errors"])[:300])
    return out["data"]


def fetch_telegram_credentials() -> tuple[dict[str, str], list[str]]:
    """Return (credentials, variable_names). Values stay in memory only."""
    project = _gql(
        "query($id:String!){ project(id:$id){ id name "
        "environments{ edges{ node{ id name } } } "
        "services{ edges{ node{ id name } } } } }",
        {"id": DEFAULT_PROJECT_ID},
    )["project"]
    envs = [e["node"] for e in project["environments"]["edges"]]
    env = next((e for e in envs if e["name"].lower() == "production"), envs[0] if envs else None)
    svcs = [e["node"] for e in project["services"]["edges"]]
    svc = next((s for s in svcs if s["id"] == DEFAULT_SERVICE_ID),
               next((s for s in svcs if s["name"] == "savdo-ai"), None))
    if not env or not svc:
        return {}, []
    variables = _gql(
        "query($projectId:String!,$environmentId:String!,$serviceId:String!){ "
        "variables(projectId:$projectId, environmentId:$environmentId, serviceId:$serviceId) }",
        {"projectId": DEFAULT_PROJECT_ID, "environmentId": env["id"], "serviceId": svc["id"]},
    ).get("variables") or {}
    if isinstance(variables, dict):
        names = sorted(variables.keys())
        creds = {k: str(variables[k]) for k in ("TELEGRAM_API_ID", "TELEGRAM_API_HASH")
                 if variables.get(k)}
        return creds, names
    if isinstance(variables, list):
        names = sorted(x.get("name") for x in variables if isinstance(x, dict) and x.get("name"))
        creds = {x["name"]: str(x.get("value", "")) for x in variables
                 if isinstance(x, dict) and x.get("name") in ("TELEGRAM_API_ID", "TELEGRAM_API_HASH")
                 and x.get("value")}
        return creds, names
    return {}, []


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Refresh the Savdo Telegram login QR")
    parser.add_argument("--check-only", action="store_true",
                        help="only report whether Railway variables exist (names/booleans)")
    parser.add_argument("--timeout", type=int, default=300,
                        help="seconds to wait for the QR scan (default 300)")
    parser.add_argument("--qr-out", default=DEFAULT_QR_OUT, help="QR PNG output path")
    args = parser.parse_args(argv)

    try:
        creds, names = fetch_telegram_credentials()
    except Exception as exc:  # never print credentials or tokens
        print(f"BLOCKED: Railway variable check failed ({type(exc).__name__}).")
        return EXIT_API

    present = {name: name in creds for name in ("TELEGRAM_API_ID", "TELEGRAM_API_HASH")}
    print("Railway variable presence (names only): " + json.dumps(present))
    if not all(present.values()):
        print("BLOCKED: TELEGRAM_API_ID and/or TELEGRAM_API_HASH are not set on the "
              "Railway savdo-ai service yet. Set them first, then rerun this command.")
        return EXIT_BLOCKED
    if args.check_only:
        print("READY: Telegram API variables exist. Run without --check-only to generate a QR.")
        return EXIT_OK

    env = os.environ.copy()
    env.update(creds)  # passed to the child process only; never printed
    print("Generating a fresh Telegram QR. It expires when this command times out "
          f"({args.timeout}s) or stops; rerun this command for a new one.")
    proc = subprocess.run(
        [sys.executable, os.path.join(REPO_ROOT, "scripts", "telegram_login.py"),
         "--mode", "qr", "--qr-out", args.qr_out, "--timeout", str(args.timeout)],
        cwd=REPO_ROOT, env=env, check=False,
    )
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
