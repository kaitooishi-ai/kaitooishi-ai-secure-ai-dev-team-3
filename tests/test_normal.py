"""
正常系のテスト（このファイルは変更しません）。

「ふつうに使える」ことを確かめます。脆弱性のテストだけだと、
何でも拒否する「壊れた修正」でも合格してしまうためです。
今のコードでも、すべて PASSED（✓）になります。
"""
from conftest import login

NEW_PASSWORD = "new-alice-pass"  # pragma: allowlist secret（テスト用の値。誤検知として除外）


def test_正しいパスワードならログインできる(client):
    resp = login(client, "alice", "alice-pass")
    assert resp.status_code == 200


def test_自分のメモは見られる(client):
    login(client, "alice", "alice-pass")
    resp = client.get("/memos/1")
    assert resp.status_code == 200
    assert resp.get_json()["title"] == "買い物リスト"


def test_自分のメモをタイトルで検索できる(client):
    login(client, "alice", "alice-pass")
    resp = client.get("/search", query_string={"q": "買い物"})
    assert resp.status_code == 200
    assert "買い物リスト" in resp.get_data(as_text=True)


def test_公開フォルダのファイルはダウンロードできる(client):
    login(client, "alice", "alice-pass")
    resp = client.get("/files", query_string={"name": "readme.txt"})
    assert resp.status_code == 200
    assert "公開用のファイルです" in resp.get_data(as_text=True)


def test_再設定URLでパスワードを変更できる(client):
    url = client.post("/password-reset/request", json={"username": "alice"}).get_json()["reset_url"]
    resp = client.post(url, json={"new_password": NEW_PASSWORD})
    assert resp.status_code == 200
    assert login(client, "alice", NEW_PASSWORD).status_code == 200
