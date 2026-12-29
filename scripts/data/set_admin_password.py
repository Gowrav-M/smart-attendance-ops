"""
Administrator Password Management & Reset Utility
Maharaja Institute of Technology Thandavapura - Smart Attendance Platform

Allows the institutional administrator to safely set or rotate their password
using hidden terminal input (zero plaintext logging).
"""

from __future__ import annotations

import getpass
import sys

ADMIN_EMAIL = "registrar@institution.edu.in"
MIN_PASSWORD_LENGTH = 8


def prompt_and_validate_password() -> str:
    print(f"\n=== Smart Attendance Administrator Password Setup ===")
    print(f"Target Administrator Account: {ADMIN_EMAIL}")
    print(f"Accepted Login Identifiers: 'admin', 'registrar', '{ADMIN_EMAIL}'\n")

    p1 = getpass.getpass("Enter new administrator password: ")
    if len(p1) < MIN_PASSWORD_LENGTH:
        print(f"Error: Password must be at least {MIN_PASSWORD_LENGTH} characters long.")
        sys.exit(1)

    p2 = getpass.getpass("Confirm new administrator password: ")
    if p1 != p2:
        print("Error: Passwords do not match.")
        sys.exit(1)

    return p1


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "--help":
        print("Usage: python scripts/set_admin_password.py")
        print("Prompts for a new administrator password and prints instructions for application.")
        return

    new_password = prompt_and_validate_password()
    print("\n[SUCCESS] Password verified locally.")
    print("To apply this password, the database administrator executes the following SQL in Supabase SQL Editor:")
    print("----------------------------------------------------------------------")
    print("UPDATE auth.users")
    print(f"SET encrypted_password = extensions.crypt('<YOUR_PASSWORD>', extensions.gen_salt('bf', 10)),")
    print("    email_confirmed_at = COALESCE(email_confirmed_at, now()),")
    print("    updated_at = now()")
    print(f"WHERE email = '{ADMIN_EMAIL}';")
    print("----------------------------------------------------------------------")
    print("Note: Replace <YOUR_PASSWORD> with the password entered above.")


if __name__ == "__main__":
    main()
