"""Manage the demo sign-in accounts in app/users.json (passwords are stored only as salted hashes).

    python tools/add_user.py add <username> <role> <user_id> [--name "Display name"]   # asks for the password
    python tools/add_user.py remove <username>
    python tools/add_user.py list
    python tools/add_user.py seed-demo [--password PW]   # demo accounts (random passwords unless --password),
                                                         # written to app/demo_logins.txt

role is one of: customer, claims_executive, claims_manager. app/demo_logins.txt is git-ignored: share it with the
team privately, never commit it.
"""
import argparse
import getpass
import os
import secrets
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import auth  # noqa: E402

DEMO = [  # username, role, LaneSure user ID, display name
    ("customer", "customer", "CU-12225", "Customer CU-12225"),
    ("customer2", "customer", "CU-10020", "Customer CU-10020"),
    ("executive", "claims_executive", "ST-003", "Claims Executive ST-003"),
    ("manager", "claims_manager", "ST-031", "Claims Manager ST-031"),
]


def upsert(users, username, role, user_id, name, password):
    users = [u for u in users if u["username"].lower() != username.lower()]
    users.append({"username": username.lower(), "role": role, "user_id": user_id, "name": name or username,
                  **auth.hash_password(password)})
    return users


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add"); a.add_argument("username"); a.add_argument("role", choices=auth.ROLES)
    a.add_argument("user_id"); a.add_argument("--name")
    r = sub.add_parser("remove"); r.add_argument("username")
    sub.add_parser("list")
    sd = sub.add_parser("seed-demo"); sd.add_argument("--password", help="one password for every demo account")
    args = p.parse_args()
    users = auth.load_users()

    if args.cmd == "add":
        pw = getpass.getpass("Password: ")
        if len(pw) < 8 or pw != getpass.getpass("Again: "):
            sys.exit("Passwords must match and be at least 8 characters.")
        auth.save_users(upsert(users, args.username, args.role, args.user_id, args.name, pw))
        print(f"saved {args.username} ({args.role}, {args.user_id})")
    elif args.cmd == "remove":
        auth.save_users([u for u in users if u["username"].lower() != args.username.lower()])
        print(f"removed {args.username}")
    elif args.cmd == "list":
        for u in users:
            print(f"{u['username']:<14} {u['role']:<18} {u['user_id']:<10} {u.get('name', '')}")
    elif args.cmd == "seed-demo":
        lines = ["# Demo sign-in accounts for the LaneSure page. Git-ignored: never commit this file.",
                 "# username | role | user ID | password"]
        for username, role, uid, name in DEMO:
            pw = args.password or secrets.token_urlsafe(9)
            users = upsert(users, username, role, uid, name, pw)
            lines.append(f"{username} | {role} | {uid} | {pw}")
        auth.save_users(users)
        out = os.path.join(os.path.dirname(auth.USERS_FILE), "demo_logins.txt")
        with open(out, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print(f"saved {len(DEMO)} demo accounts to {auth.USERS_FILE}; passwords in {out}")


if __name__ == "__main__":
    main()
