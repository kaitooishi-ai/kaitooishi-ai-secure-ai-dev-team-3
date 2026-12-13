"""
テストの準備（このファイルは変更しません）。

テストごとに新しいアプリとデータベースを作るので、
ほかのテストの結果に影響されません。
"""
import pytest

from memo_app.app import create_app


@pytest.fixture
def client():
    """研修用アプリに、本物の利用者のようにリクエストを送る道具"""
    app = create_app()
    with app.test_client() as c:
        yield c


def login(client, username, password):
    """ログインを試して、アプリの応答を返す"""
    return client.post("/login", json={"username": username, "password": password})
