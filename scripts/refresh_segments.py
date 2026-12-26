"""Run an owner-authorized segment refresh batch without retaining contact data."""

import os
from urllib.parse import urlsplit

import httpx


def refresh(client, tenant, token):
    if not tenant or not token:
        raise ValueError("A scoped merchant session and tenant are required")
    headers = {"X-Tenant": tenant, "Authorization": "Bearer " + token}
    count = 0
    for offset in range(0, 1000, 100):
        page = client.get("/api/v1/segments", headers=headers, params={"offset": offset})
        if page.status_code != 200:
            raise RuntimeError(f"Segment list failed with HTTP {page.status_code}")
        entries = page.json()
        for item in entries:
            response = client.post("/api/v1/segments/" + item["id"] + "/refresh", headers=headers)
            if response.status_code != 200:
                raise RuntimeError(
                    f"Refresh stopped at item {count + 1} with HTTP {response.status_code}"
                )
            count += 1
        if len(entries) < 100:
            return count
    raise RuntimeError("Batch reached the 1000-segment cap. Check scope before continuing.")


if __name__ == "__main__":
    target = os.environ["PUBLIC_WEB_URL"]
    url = urlsplit(target)
    if (
        url.scheme != "https"
        or not url.hostname
        or url.username
        or url.path not in ("", "/")
        or url.query
        or url.fragment
    ):
        raise SystemExit("Supply the trusted HTTPS deployment origin only")
    with httpx.Client(
        base_url=target, timeout=20, trust_env=False, follow_redirects=False
    ) as client:
        print(
            "Segments refreshed",
            refresh(client, os.environ["GROVE_TENANT"], os.environ["GROVE_ACCESS_TOKEN"]),
        )
