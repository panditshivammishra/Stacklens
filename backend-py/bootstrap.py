import argparse
import asyncio

from app.auth.crypto import hash_password, new_id
from app.db.postgres import close_db, execute, init_db, query
from app.routes.admin import issue_key, service_row_id


async def main(email: str, password: str, org_name: str, service_name: str) -> None:
    await init_db()
    try:
        existing = await query("SELECT id, org_id FROM users WHERE email = $1", email)
        if existing:
            user_id, org_id = existing[0]["id"], existing[0]["org_id"]
            print(f"Using existing account {email}")
        else:
            org_id, user_id = new_id(), new_id()
            await execute("INSERT INTO orgs (id, name) VALUES ($1, $2)", org_id, org_name)
            await execute(
                """INSERT INTO users (id, org_id, email, password_hash, role)
                   VALUES ($1, $2, $3, $4, 'owner')""",
                user_id, org_id, email, hash_password(password),
            )
            print(f"Created org '{org_name}' and user {email}")

        service_id = service_row_id(org_id, service_name)
        if not await query("SELECT id FROM services WHERE id = $1", service_id):
            await execute(
                """INSERT INTO services (id, name, org_id, first_seen, last_seen)
                   VALUES ($1, $2, $3, NOW(), NOW())""",
                service_id, service_name, org_id,
            )
            print(f"Created service '{service_name}'")

        raw_key = await issue_key(org_id, service_id)

        print(
            f"\n{'=' * 68}\n"
            f"  Dashboard login : {email} / {password}\n"
            f"  Service         : {service_name}\n"
            f"  API KEY         : {raw_key}\n"
            f"{'=' * 68}\n"
            "  Copy the key into your SDK config - it is not stored anywhere\n"
            "  in readable form and cannot be shown again:\n\n"
            f"      stacklens({{ serviceId: '{service_name}',\n"
            f"                  apiKey: '{raw_key}',\n"
            "                  backendUrl: 'http://localhost:4001' })\n"
        )
    finally:
        await close_db()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="First-run setup for Stacklens")
    p.add_argument("--email", default="demo@stacklens.dev")
    p.add_argument("--password", default="demo-password-123")
    p.add_argument("--org", default="Demo Org")
    p.add_argument("--service", default="shop-api")
    a = p.parse_args()
    asyncio.run(main(a.email, a.password, a.org, a.service))
