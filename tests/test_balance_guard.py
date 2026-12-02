from balance_guard import TenantPolicy, balance_value, protect_tenant


class FakeClient:
    def __init__(self, balance: float) -> None:
        self._balance = balance
        self.calls: list[tuple[str, tuple[object, ...]]] = []

    def balance(self):
        self.calls.append(("balance", ()))
        return {"ok": True, "data": {"balance": self._balance}}

    def configure_autorecharge(self, trigger_balance, recharge_amount):
        self.calls.append(("configure", (trigger_balance, recharge_amount)))
        return {"ok": True, "data": {}}

    def send_notice(self, to, subject, body):
        self.calls.append(("email", (to, subject, body)))
        return {"ok": True, "data": {"message_id": "msg_1"}}


def test_low_balance_arms_recharge_and_notifies_owner():
    client = FakeClient(2.5)
    result = protect_tenant(client, TenantPolicy("acme", "owner@example.com"))

    assert result == "acme: recharge configured (2.5)"
    assert [name for name, _ in client.calls] == ["balance", "configure", "email"]


def test_balance_parser_accepts_balance_usd():
    assert balance_value({"ok": True, "data": {"balance_usd": 7.25}}) == 7.25
