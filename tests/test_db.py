"""원장·감사 테스트 (LED-01~04)"""
def test_audit_chain_detects_tamper(ledger):
    for i in range(5):
        ledger.audit("tester", "act", f"t{i}", {"i": i})
    assert ledger.verify_audit_chain() is None
    row = ledger.one("SELECT id FROM audit_log ORDER BY id LIMIT 1 OFFSET 3")
    ledger.execute("UPDATE audit_log SET payload_json='{\"i\": 99}' WHERE id=?", (row["id"],))
    assert ledger.verify_audit_chain() == row["id"]


def test_kill_switch_revokes_tokens(ledger):
    ledger.execute("INSERT INTO tokens(token, task_id, scope, issued_at, expires_at) VALUES ('t','x','publish','a','z')")
    ledger.set_kill_switch(True, "CEO", "test")
    assert ledger.kill_switch_on()
    assert ledger.one("SELECT used_at FROM tokens WHERE token='t'")["used_at"].startswith("revoked")
    ledger.set_kill_switch(False, "CEO")
    assert not ledger.kill_switch_on()


def test_next_id_sequence(ledger):
    from aicompany.state_machine import create_task
    a = create_task(ledger, type="research.trend", created_by="PMO.TASK", acceptance_criteria=["x"])
    b = create_task(ledger, type="research.trend", created_by="PMO.TASK", acceptance_criteria=["x"])
    assert a == "T-20261215-0001" and b == "T-20261215-0002"
