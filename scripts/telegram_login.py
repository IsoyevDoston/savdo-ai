"""Telegram login helper for the Savdo seller account (David's own).

Two modes:

  QR (default, recommended):
      TELEGRAM_API_ID=... TELEGRAM_API_HASH=... \
      python3 scripts/telegram_login.py --mode qr
      Writes a QR image to ~/workspace/your_files/telegram-qr.png.
      David opens it and scans with Telegram -> Settings -> Devices
      -> Link Desktop Device. No code is typed anywhere.

  Code fallback:
      TELEGRAM_PHONE=+998... python3 scripts/telegram_login.py \
          --mode code --code-file /tmp/tg-code.txt
      The login code is read from the file (never argv, never shell
      history). The script waits for the file to appear/fill.

Two-step verification: if Telegram asks for the cloud password, the
script reads it from --password-file when given; otherwise it exits
with code 3 and a clear message. The password never goes through
argv, stdin prompts in shared terminals, or chat.

On success the script prints only "SESSION OK" (plus next-step
instructions) and writes the session string to .session with 0600
permissions. Move it into Railway variables via secure entry, then
DELETE the file. The session string is never printed.

Secrets discipline: api_id/api_hash/phone come from the environment
only. Nothing secret is hardcoded in this file.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_QR_OUT = os.path.expanduser("~/workspace/your_files/telegram-qr.png")
DEFAULT_SESSION_OUT = os.path.join(REPO_ROOT, ".session")

EXIT_OK = 0
EXIT_USAGE = 2
EXIT_2FA_NEEDED = 3
EXIT_TIMEOUT = 4
EXIT_LOGIN_FAILED = 5


# ---------------------------------------------------------------- helpers

def parse_args(argv=None):
    p = argparse.ArgumentParser(description="Savdo Telegram login helper")
    p.add_argument("--mode", choices=("qr", "code"), default="qr",
                   help="qr (default) or code fallback")
    p.add_argument("--code-file", default="",
                   help="file containing the login code (code mode)")
    p.add_argument("--password-file", default="",
                   help="file containing the 2FA cloud password, if needed")
    p.add_argument("--qr-out", default=DEFAULT_QR_OUT,
                   help="where to write the QR PNG (qr mode)")
    p.add_argument("--session-out", default=DEFAULT_SESSION_OUT,
                   help="where to write the session string (0600)")
    p.add_argument("--timeout", type=int, default=300,
                   help="seconds to wait for scan/code (default 300)")
    return p.parse_args(argv)


def read_secret_file(path: str) -> str:
    """Read a secret from a file, stripped. Empty string if absent."""
    if not path:
        return ""
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def wait_for_secret_file(path: str, timeout: int, poll_s: float = 2.0,
                         _sleep=time.sleep, _now=time.monotonic) -> str:
    """Poll until the file has non-empty content or timeout hits."""
    deadline = _now() + timeout
    while True:
        value = read_secret_file(path)
        if value:
            return value
        if _now() >= deadline:
            return ""
        _sleep(poll_s)


def write_session_file(path: str, session_string: str) -> None:
    """Write the session string with owner-only permissions."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, (session_string.strip() + "\n").encode("utf-8"))
    finally:
        os.close(fd)
    os.chmod(path, 0o600)


def env_credentials() -> tuple[int, str, str]:
    """(api_id, api_hash, phone) from env; SystemExit naming what's missing."""
    api_id_raw = os.environ.get("TELEGRAM_API_ID", "").strip()
    api_hash = os.environ.get("TELEGRAM_API_HASH", "").strip()
    phone = os.environ.get("TELEGRAM_PHONE", "").strip()
    missing = []
    if not api_id_raw:
        missing.append("TELEGRAM_API_ID")
    if not api_hash:
        missing.append("TELEGRAM_API_HASH")
    if missing:
        raise SystemExit(
            "Missing environment variables: " + ", ".join(missing)
            + " (from my.telegram.org -> API development tools). "
            "Set them in the environment, never in this file."
        )
    if not api_id_raw.isdigit():
        raise SystemExit("TELEGRAM_API_ID must be a number.")
    return int(api_id_raw), api_hash, phone


def render_qr_png(url: str, out_path: str) -> bool:
    """Render the login URL as a QR PNG. False when no QR lib exists."""
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    try:
        import segno
        segno.make(url, error="m").save(out_path, scale=8, border=2)
        return True
    except ImportError:
        pass
    try:
        import qrcode
        qrcode.make(url).save(out_path)
        return True
    except ImportError:
        return False


# ---------------------------------------------------------------- login

async def _finish(client, args) -> int:
    session_string = client.session.save()
    write_session_file(args.session_out, session_string)
    await client.disconnect()
    print("SESSION OK")
    print(f"Session written to {args.session_out} (0600).")
    print("Next: put its content into Railway -> savdo-ai -> Variables "
          "as TELEGRAM_SESSION_STRING via secure entry, then DELETE "
          "the file. Never paste it in chat.")
    return EXIT_OK


async def _handle_2fa(client, args) -> int:
    password = read_secret_file(args.password_file)
    if not password:
        print("2FA PASSWORD NEEDED: Telegram asked for the cloud "
              "password. Re-run with --password-file pointing to a "
              "file containing it (secure entry only, never chat).")
        await client.disconnect()
        return EXIT_2FA_NEEDED
    await client.sign_in(password=password)
    return await _finish(client, args)


async def login_qr(client, args) -> int:
    from telethon.errors import SessionPasswordNeededError

    qr = await client.qr_login()
    if render_qr_png(qr.url, args.qr_out):
        print(f"QR written to {args.qr_out}. Scan it with Telegram "
              "-> Settings -> Devices -> Link Desktop Device.")
    else:
        # No QR library: fall back to the raw login URL in a file.
        url_path = args.qr_out + ".url.txt"
        with open(url_path, "w", encoding="utf-8") as fh:
            fh.write(qr.url + "\n")
        print(f"No QR library installed; login URL written to {url_path}. "
              "Install segno (pip install segno) and re-run for a PNG.")
    try:
        await qr.wait(timeout=args.timeout)
    except SessionPasswordNeededError:
        return await _handle_2fa(client, args)
    except asyncio.TimeoutError:
        print("QR scan timed out. Re-run to get a fresh QR.")
        await client.disconnect()
        return EXIT_TIMEOUT
    return await _finish(client, args)


async def login_code(client, args, phone: str) -> int:
    from telethon.errors import SessionPasswordNeededError

    if not phone:
        print("TELEGRAM_PHONE is not set (needed for code mode).")
        return EXIT_USAGE
    if not args.code_file:
        print("Code mode needs --code-file <path>.")
        return EXIT_USAGE
    sent = await client.send_code_request(phone)
    print(f"Login code sent. Waiting for it in {args.code_file} "
          f"(up to {args.timeout}s)...")
    code = wait_for_secret_file(args.code_file, args.timeout)
    if not code:
        print("No code arrived in the file before timeout.")
        await client.disconnect()
        return EXIT_TIMEOUT
    try:
        await client.sign_in(phone=phone, code=code,
                             phone_code_hash=sent.phone_code_hash)
    except SessionPasswordNeededError:
        return await _handle_2fa(client, args)
    return await _finish(client, args)


async def main(argv=None) -> int:
    args = parse_args(argv)
    api_id, api_hash, phone = env_credentials()
    try:
        from telethon import TelegramClient
        from telethon.sessions import StringSession
    except ImportError:
        print("Telethon is not installed. Run: pip install -r requirements.txt")
        return EXIT_USAGE

    client = TelegramClient(StringSession(), api_id, api_hash)
    await client.connect()
    try:
        if await client.is_user_authorized():
            return await _finish(client, args)
        if args.mode == "qr":
            return await login_qr(client, args)
        return await login_code(client, args, phone)
    except Exception as exc:  # never leak secrets in tracebacks
        print(f"Login failed: {type(exc).__name__}. "
              "Check api_id/api_hash and try again.")
        try:
            await client.disconnect()
        except Exception:
            pass
        return EXIT_LOGIN_FAILED


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
