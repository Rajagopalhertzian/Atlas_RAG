#!/usr/bin/env python3
"""Mint a development JWT token for local testing.

Usage:
    python scripts/mint_dev_token.py --user alice --tenant acme
    python scripts/mint_dev_token.py --user bob --tenant acme --roles admin --groups engineers
"""

import argparse
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from atlasrag.core.config import get_settings
from atlasrag.core.security import create_token_pair


def main():
    parser = argparse.ArgumentParser(description="Mint a development JWT token")
    parser.add_argument("--user", required=True, help="User ID")
    parser.add_argument("--tenant", default="default", help="Tenant ID (default: default)")
    parser.add_argument("--roles", nargs="*", default=[], help="Role list")
    parser.add_argument("--groups", nargs="*", default=[], help="Group list")
    parser.add_argument("--expiry-minutes", type=int, default=60, help="Token expiry in minutes")
    parser.add_argument("--output", choices=["json", "env", "raw"], default="json", help="Output format")

    args = parser.parse_args()

    # Load settings to get JWT secret
    settings = get_settings()

    # Create token pair
    token_pair = create_token_pair(
        user_id=args.user,
        tenant_id=args.tenant,
        groups=args.groups,
        roles=args.roles,
    )

    if args.output == "json":
        import json
        print(json.dumps({
            "access_token": token_pair.access_token,
            "refresh_token": token_pair.refresh_token,
            "token_type": token_pair.token_type,
            "expires_in": token_pair.expires_in,
            "user": args.user,
            "tenant": args.tenant,
            "roles": args.roles,
            "groups": args.groups,
        }, indent=2))
    elif args.output == "env":
        print(f"export ATLASRAG_ACCESS_TOKEN={token_pair.access_token}")
        print(f"export ATLASRAG_REFRESH_TOKEN={token_pair.refresh_token}")
        print(f"export ATLASRAG_TENANT={args.tenant}")
        print(f"export ATLASRAG_USER={args.user}")
    else:  # raw
        print(token_pair.access_token)


if __name__ == "__main__":
    main()
