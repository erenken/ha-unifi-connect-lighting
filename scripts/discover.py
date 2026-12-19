"""Read and summarize the local Connect inventory; never send panel commands."""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import aiohttp

from custom_components.unifi_connect_lighting.api import (
    ConnectClient,
    ConnectError,
    InvalidHost,
    normalize_origin,
)
from custom_components.unifi_connect_lighting.models import diagnostic_summary


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", help="Console host (HTTPS by default) or explicit HTTP(S) origin")
    parser.add_argument(
        "--insecure",
        action="store_true",
        help="Opt out of TLS verification for a trusted local console only",
    )
    args = parser.parse_args()
    try:
        host = normalize_origin(args.host)
    except InvalidHost as err:
        print(err, file=sys.stderr)
        return 2
    if host.startswith("http://"):
        print("Warning: HTTP sends credentials and session data unencrypted.", file=sys.stderr)
    elif args.insecure:
        print("Warning: HTTPS certificate verification is disabled.", file=sys.stderr)
    username = input("Local UniFi username: ")
    password = getpass.getpass("Local UniFi password: ")
    async with aiohttp.ClientSession(
        cookie_jar=aiohttp.CookieJar(unsafe=True), trust_env=False
    ) as session:
        client = ConnectClient(session, host, username, password, verify_ssl=not args.insecure)
        try:
            devices = await client.get_devices()
        except ConnectError as err:
            print(err, file=sys.stderr)
            return 1
    print(json.dumps(diagnostic_summary(devices), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
