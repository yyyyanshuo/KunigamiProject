import pytest
from core.migration_gate import claim, database, recover, save


def test_mobile_gate(accounts_client, tmp_path, monkeypatch):
    monkeypatch.setattr("blueprints.admin.DATA_ROOT", str(tmp_path))
    url = "/api/admin/migration"
    client = accounts_client
    assert client.get(url).json["jobs"] == []
    assert "migration-email" in client.get("/admin/dashboard").text
    body = dict(action="start", email="Example@example.test", ownership=True)
    headers = {"X-Requested-With": "XMLHttpRequest"}

    def post(**data):
        return client.post(url, json=data, headers=headers)

    assert client.post(url, json=body).status_code == 403
    assert post(action="start", email="bad", ownership=True).status_code == 409
    assert post(**body).status_code == 200
    assert post(**body).status_code == 409
    job = claim(tmp_path)
    assert job["email"] == "example@example.test"
    assert claim(tmp_path) is None
    with database(tmp_path) as db:
        save(db, job["id"], "conflict", "existing data", fingerprint="stamp")
    visible = client.get(url).json["jobs"][0]
    assert "fingerprint" not in visible
    action = dict(action="replace", id=job["id"], revision=visible["revision"])
    assert post(**action, email="other@example.test").status_code == 409
    assert post(**action, email=job["email"]).status_code == 200
    assert post(**action, email=job["email"]).status_code == 409
    assert claim(tmp_path)["approval"] == "stamp"
    recover(tmp_path)
    blocked = client.get(url).json["jobs"][0]
    assert blocked["state"] == "blocked"
    assert post(action="cancel", id=job["id"], revision=blocked["revision"]).status_code == 200
    assert not claim(tmp_path)
    assert post(**body).status_code == 200
    job = claim(tmp_path)
    with database(tmp_path) as db:
        save(db, job["id"], "installing", "switch")
    recover(tmp_path)
    assert client.get(url).json["jobs"][0]["state"] == "review"
    assert claim(tmp_path) is None
    monkeypatch.setenv("SAKI_ADMIN_USER_IDS", "2")
    assert client.get(url).status_code == 403
    assert post(**body).status_code == 403
    with client.session_transaction() as sess:
        sess.clear()
    assert client.get(url).status_code == 401


@pytest.mark.parametrize("lang,heading", [("zh-CN","旧站账号迁移"), ("ja","旧サイトからの移行"),
                                         ("en","Moving from the old site")])
def test_guide(accounts_client, lang, heading):
    accounts_client.post("/api/ui/language", json={"user_language": lang})
    assert f'id="legacy-migration">{heading}' in accounts_client.get("/guide").text
