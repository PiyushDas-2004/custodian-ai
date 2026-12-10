"""Create disposable Keycloak users for the loopback Compose integration run."""

import json
import os
from urllib.parse import urlencode
from urllib.request import Request, urlopen

KEYCLOAK = "http://localhost:8080"
REALM = "/admin/realms/custodian"


def request(path, *, token=None, data=None, expected=200, form=False):
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = None
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
        body = (urlencode(data) if form else json.dumps(data)).encode()
    with urlopen(Request(KEYCLOAK + path, data=body, headers=headers), timeout=10) as response:
        if response.status != expected:
            raise RuntimeError(f"{path}: expected HTTP {expected}, got {response.status}")
        raw = response.read()
        return json.loads(raw) if raw else response.headers.get("Location")


def main():
    admin = request("/realms/master/protocol/openid-connect/token", form=True, data={
        "client_id": "admin-cli",
        "grant_type": "password",
        "username": "custodian-admin",
        "password": os.environ["KEYCLOAK_ADMIN_PASSWORD"],
    })["access_token"]
    profile = request(f"{REALM}/users/profile", token=admin)
    tenant = next(attribute for attribute in profile["attributes"] if attribute["name"] == "tenant")
    if tenant["permissions"]["edit"] != ["admin"]:
        raise RuntimeError("Only Keycloak administrators may assign tenants")
    for role, tenant_id in (("operator", "smoke-a"), ("manager", "smoke-a"), ("auditor", "smoke-b")):
        username = f"smoke-{role}"
        location = request(f"{REALM}/users", token=admin, expected=201, data={
            "username": username,
            "enabled": True,
            "firstName": "Synthetic",
            "lastName": role.title(),
            "email": f"{username}@example.invalid",
            "emailVerified": True,
            "attributes": {"tenant": [tenant_id]},
            "credentials": [{
                "type": "password", "value": os.environ["CUSTODIAN_PROFILE_USER_PASSWORD"], "temporary": False,
            }],
        })
        user_id = location.rstrip("/").rsplit("/", 1)[-1]
        mapping = request(f"{REALM}/roles/{role}", token=admin)
        request(f"{REALM}/users/{user_id}/role-mappings/realm", token=admin, data=[mapping], expected=204)
    print("Created three synthetic realm users with one role each across two tenants")


if __name__ == "__main__":
    main()
