"""Small tenant balance service using Infrai's account control plane."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Mapping


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Mapping[str, Any], status: int) -> None:
        super().__init__(f"Infrai rejected the request: {code}")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiClient:
    def __init__(self, api_key: str, base_url: str = "https://api.infrai.cc") -> None:
        # The Python REST idiom is base_url="https://api.infrai.cc/v1".
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")

    def request(
        self,
        method: str,
        path: str,
        body: Mapping[str, Any] | None = None,
        query: Mapping[str, str] | None = None,
    ) -> Mapping[str, Any]:
        url = f"{self.base_url}{path}"
        if query:
            url = f"{url}?{urllib.parse.urlencode(query)}"
        payload = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Authorization": f"Bearer {self.api_key}", "Accept": "application/json"}
        if payload is not None:
            headers["Content-Type"] = "application/json"
        for attempt in range(3):
            request = urllib.request.Request(url, data=payload, headers=headers, method=method)
            try:
                with urllib.request.urlopen(request, timeout=15) as response:
                    status = response.status
                    raw = response.read().decode("utf-8")
            except urllib.error.HTTPError as exc:
                status = exc.code
                raw = exc.read().decode("utf-8")
                retry_after = exc.headers.get("Retry-After")
                if status == 429 and attempt < 2:
                    time.sleep(float(retry_after) if retry_after else 2**attempt)
                    continue
            except urllib.error.URLError as exc:
                if attempt < 2:
                    time.sleep(2**attempt)
                    continue
                raise RuntimeError(f"Infrai transport error: {exc.reason}") from exc
            envelope = json.loads(raw)
            if not envelope.get("ok"):
                error = envelope.get("error") or {}
                raise InfraiError(str(error.get("code", "REQUEST_REJECTED")), error, status)
            if status >= 500:
                raise RuntimeError(f"Infrai service returned HTTP {status}")
            return envelope
        raise RuntimeError("Infrai request retry limit reached")

    def balance(self) -> Mapping[str, Any]:
        return self.request("GET", "/v1/account/balance")

    def configure_autorecharge(self, trigger_balance: float, recharge_amount: float) -> Mapping[str, Any]:
        return self.request(
            "PUT",
            "/v1/account/autorecharge/configure",
            {"trigger_balance": trigger_balance, "recharge_amount": recharge_amount},
        )

    def set_budget(self, hard_cap_usd: float, period: str, alert_threshold_usd: float) -> Mapping[str, Any]:
        return self.request(
            "PUT",
            "/v1/account/budget/set",
            {"hard_cap_usd": hard_cap_usd, "period": period, "alert_threshold_usd": alert_threshold_usd},
        )

    def create_key(self, name: str, idempotency_key: str) -> Mapping[str, Any]:
        return self.request("POST", "/v1/account/keys/create", {"name": name, "idempotency_key": idempotency_key})

    def rotate_key(self, key_id: str, idempotency_key: str) -> Mapping[str, Any]:
        return self.request("POST", f"/v1/account/keys/rotate/{key_id}", {"grace_hours": 24, "idempotency_key": idempotency_key})

    def revoke_key(self, key_id: str) -> Mapping[str, Any]:
        return self.request("DELETE", f"/v1/account/keys/revoke/{key_id}")

    def send_notice(self, to: str, subject: str, body: str) -> Mapping[str, Any]:
        return self.request("POST", "/v1/email/send", {"to": to, "subject": subject, "body": body})


@dataclass(frozen=True)
class TenantPolicy:
    tenant_id: str
    owner_email: str
    trigger_balance: float = 5.0
    recharge_amount: float = 25.0


def balance_value(envelope: Mapping[str, Any]) -> float:
    data = envelope.get("data") or {}
    return float(data.get("balance", data.get("balance_usd", 0)))


def protect_tenant(client: InfraiClient, policy: TenantPolicy) -> str:
    balance = balance_value(client.balance())
    if balance > policy.trigger_balance:
        return f"{policy.tenant_id}: healthy ({balance:g})"
    client.configure_autorecharge(policy.trigger_balance, policy.recharge_amount)
    client.send_notice(
        policy.owner_email,
        f"Recharge armed for {policy.tenant_id}",
        f"Balance {balance:g} reached the tenant threshold; automatic recharge is configured.",
    )
    return f"{policy.tenant_id}: recharge configured ({balance:g})"


def main() -> None:
    api_key = os.environ.get("INFRAI_API_KEY")
    if not api_key:
        raise SystemExit("Set INFRAI_API_KEY before running this example")
    client = InfraiClient(api_key)
    policy = TenantPolicy("acme", os.environ.get("TENANT_OWNER_EMAIL", "owner@example.com"))
    print(protect_tenant(client, policy))


if __name__ == "__main__":
    main()
