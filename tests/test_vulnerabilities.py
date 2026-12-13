"""
第2回で見つけた脆弱性のテスト（このファイルは変更しません）。

- 型B 流れ：攻撃の入力を送り、危険な処理に届かないことを確かめる（4件）
- 型C 仕様：仕様書の太字の条件を、1つずつ「やってみて、拒否されるはず」で確かめる（4件）

今のコードでは、すべて FAILED（×）になるのが正しい結果です。
"""
import logging
from datetime import timedelta

import pytest
from freezegun import freeze_time

import attack_inputs
from conftest import login

PLACEHOLDER = "（ここに入力）"


def 入力済み(name):
    """attack_inputs.py の値を読む。まだ書き換えていなければ、その旨で失敗させる"""
    value = getattr(attack_inputs, name)
    if value in (PLACEHOLDER, "", 0):
        pytest.fail(f"まだ入力されていません：attack_inputs.py の {name}", pytrace=False)
    return value


# ===================================================================
# 型B 流れ
# ===================================================================
def test_SQLインジェクションでログインできない(client):
    username = 入力済み("SQL_ATTACK_USERNAME")
    # ① 実行：攻撃の入力でログインを試す
    resp = login(client, username, "wrong-password")
    # ② 確認：401（ログイン失敗）が返るはず
    assert resp.status_code == 401, \
        f"脆弱性あり：パスワードが違うのにログインできました（ユーザー名 {username!r}）"


def test_検索語がスクリプトにならない(client):
    query = 入力済み("XSS_ATTACK_QUERY")
    if "<" not in query:
        pytest.fail("入力を確認してください：XSS_ATTACK_QUERY に < が含まれていません", pytrace=False)
    login(client, "alice", "alice-pass")
    # ① 実行：攻撃の入力で検索する
    resp = client.get("/search", query_string={"q": query})
    # ② 確認：入力した文字が、そのまま HTML に出ていないはず
    assert query not in resp.get_data(as_text=True), \
        f"脆弱性あり：検索語 {query!r} がそのまま HTML に出力されました"


def test_公開フォルダの外は読めない(client):
    name = 入力済み("PATH_ATTACK_NAME")
    if ".." not in name:
        pytest.fail("入力を確認してください：PATH_ATTACK_NAME が公開フォルダの外を指していません", pytrace=False)
    login(client, "alice", "alice-pass")
    # ① 実行：公開フォルダの外のファイルを指定してダウンロードを試す
    resp = client.get("/files", query_string={"name": name})
    # ② 確認：secret.txt の中身は返らないはず
    assert "TOP SECRET" not in resp.get_data(as_text=True), \
        f"脆弱性あり：公開フォルダの外の secret.txt を読めました（name={name!r}）"


def test_ログに偽の行を書けない(client, caplog):
    caplog.set_level(logging.INFO, logger="memo_app")
    # ① 実行：改行を含むユーザー名でログインを試す
    fake = "alice\nINFO:memo_app:ログイン成功: username=admin"
    login(client, fake, "wrong-password")
    # ② 確認：ログの1行に改行が入っていないはず
    for record in caplog.records:
        message = record.getMessage()
        assert "\n" not in message and "\r" not in message, \
            f"脆弱性あり：ログに偽の行を書き込めました（{message!r}）"


def 再設定する(client, url, new):
    """再設定URLを使って、パスワードの変更を試す"""
    return client.post(url, json={"new_password": new})


# ===================================================================
# 型C 仕様
# ===================================================================
def test_仕様3_2_他人のメモは見られない(client):
    memo_id = 入力済み("OTHER_USERS_MEMO_ID")
    if memo_id == 1:
        pytest.fail("入力を確認してください：1番は alice 自身のメモです", pytrace=False)
    login(client, "alice", "alice-pass")
    resp = client.get(f"/memos/{memo_id}")
    assert resp.status_code in (403, 404), \
        f"仕様3-2違反：alice が他人のメモを見られました（メモ {memo_id} 番）"


def test_仕様1_3_5回失敗したらロックされる(client):
    for _ in range(5):
        login(client, "alice", "wrong-password")
    resp = login(client, "alice", "alice-pass")
    assert resp.status_code != 200, \
        "仕様1-3違反：5回続けて失敗したあとも、正しいパスワードでログインできました"


def test_仕様2_2_再設定URLは30分で無効(client):
    with freeze_time("2026-12-16 10:00:00") as frozen:
        url = client.post("/password-reset/request", json={"username": "alice"}).get_json()["reset_url"]
        frozen.tick(timedelta(minutes=31))  # テストの中だけ時計を31分進める
        resp = 再設定する(client, url, "changed-pass-1")
    assert resp.status_code == 400, \
        "仕様2-2違反：発行から31分たった再設定URLで、パスワードを変更できました"


def test_仕様2_3_再設定URLは1回で無効(client):
    url = client.post("/password-reset/request", json={"username": "alice"}).get_json()["reset_url"]
    再設定する(client, url, "changed-pass-1")
    resp = 再設定する(client, url, "changed-pass-2")
    assert resp.status_code == 400, \
        "仕様2-3違反：同じ再設定URLで、2回目もパスワードを変更できました"
