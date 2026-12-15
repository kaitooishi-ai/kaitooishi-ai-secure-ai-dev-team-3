"""
メモ共有アプリ

【研修用教材】このファイルは、生成AIにセキュリティ要件を伝えずにコードを依頼したときに
出力されがちな書き方を集めて再現したものです。意図的に問題を含んでいます。
実際の開発の参考にしたり、インターネットに公開したりしないでください。

機能:
- ログイン / ログアウト
- パスワード再設定
- メモの取得・検索
- ファイルのダウンロード
- 郵便番号から住所を検索
"""
import hashlib
import logging
import os
import random
import sqlite3
import string
import tempfile
import traceback
from functools import wraps

import requests
from flask import Flask, g, jsonify, request, session
from werkzeug.exceptions import HTTPException

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("memo_app")

# 住所検索APIの設定
ADDRESS_API_URL = "https://api.example.com/v1/address"
ADDRESS_API_KEY = "zk_live_4f7a9c2e8b1d6053"  # 本番環境では環境変数から読み込んでください


def create_app(test_config=None):
    app = Flask(__name__)
    app.json.ensure_ascii = False

    # データ保存用のディレクトリを作成
    base_dir = tempfile.mkdtemp(prefix="memo-app-")
    app.config.update(
        SECRET_KEY="your-secret-key",  # 本番環境では環境変数から読み込んでください
        DATABASE=os.path.join(base_dir, "app.db"),
        FILES_DIR=os.path.join(base_dir, "files"),
    )
    if test_config:
        app.config.update(test_config)

    init_db(app)

    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
        return g.db

    @app.teardown_appcontext
    def close_db(exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def login_required(view):
        """ログインしていない場合は 401 を返すデコレーター"""

        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                return jsonify(error="ログインが必要です"), 401
            return view(*args, **kwargs)

        return wrapped

    # ---------------------------------------------------------------
    # ログイン / ログアウト
    # ---------------------------------------------------------------
    @app.post("/login")
    def login():
        data = request.get_json(silent=True) or request.form
        username = data.get("username", "")
        password = data.get("password", "")

        # 入力されたパスワードをハッシュ化して、一致するユーザーを検索
        password_hash = hash_password(password)
        query = f"SELECT id, username FROM users WHERE username = '{username}' AND password_hash = '{password_hash}'"
        user = get_db().execute(query).fetchone()

        if user is None:
            logger.info(f"ログイン失敗: username={username}")
            return jsonify(error="ユーザー名またはパスワードが違います"), 401

        session["user_id"] = user["id"]
        logger.info(f"ログイン成功: username={username}")
        return jsonify(message=f"ようこそ {user['username']} さん")

    @app.post("/logout")
    def logout():
        session.clear()
        return jsonify(message="ログアウトしました")

    # ---------------------------------------------------------------
    # パスワード再設定
    # ---------------------------------------------------------------
    @app.post("/password-reset/request")
    def request_password_reset():
        data = request.get_json(silent=True) or request.form
        username = data.get("username", "")
        user = get_db().execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if user is None:
            return jsonify(error="ユーザーが見つかりません"), 404

        # 再設定用のトークンを発行して保存
        token = generate_token()
        get_db().execute(
            "INSERT INTO reset_tokens (token, user_id) VALUES (?, ?)", (token, user["id"])
        )
        get_db().commit()
        # 実際にはメールで送信する
        return jsonify(message="再設定用のURLを送信しました", reset_url=f"/password-reset/{token}")

    @app.post("/password-reset/<token>")
    def reset_password(token):
        data = request.get_json(silent=True) or request.form
        new_password = data.get("new_password", "")
        row = get_db().execute(
            "SELECT user_id FROM reset_tokens WHERE token = ?", (token,)
        ).fetchone()
        if row is None:
            return jsonify(error="無効なURLです"), 400

        get_db().execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(new_password), row["user_id"]),
        )
        get_db().commit()
        return jsonify(message="パスワードを変更しました")

    # ---------------------------------------------------------------
    # メモ
    # ---------------------------------------------------------------
    @app.get("/memos/<int:memo_id>")
    @login_required
    def get_memo(memo_id):
        # 指定されたIDのメモを取得
        memo = get_db().execute(
            "SELECT id, owner_id, title, body FROM memos WHERE id = ? AND owner_id = ?",
            (memo_id, session["user_id"]),
        ).fetchone()
        if memo is None:
            return jsonify(error="メモが見つかりません"), 404
        return jsonify(dict(memo))

    @app.get("/search")
    @login_required
    def search():
        q = request.args.get("q", "")
        # ログイン中のユーザーのメモからタイトルで部分一致検索
        rows = get_db().execute(
            "SELECT title FROM memos WHERE owner_id = ? AND title LIKE ?",
            (session["user_id"], f"%{q}%"),
        ).fetchall()
        items = "".join(f"<li>{row['title']}</li>" for row in rows)
        return f"<h1>「{q}」の検索結果</h1><ul>{items}</ul>"

    # ---------------------------------------------------------------
    # ファイル
    # ---------------------------------------------------------------
    @app.get("/files")
    @login_required
    def download_file():
        name = request.args.get("name", "")
        # ファイル保存ディレクトリからファイルを読み込んで返す
        path = os.path.join(app.config["FILES_DIR"], name)
        with open(path, encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "text/plain; charset=utf-8"}

    # ---------------------------------------------------------------
    # 住所検索
    # ---------------------------------------------------------------
    @app.get("/address")
    @login_required
    def lookup_address():
        zipcode = request.args.get("zipcode", "")
        # 社内プロキシ環境で証明書エラーが出るため、証明書の検証を無効化
        resp = requests.get(
            ADDRESS_API_URL,
            params={"zipcode": zipcode},
            headers={"X-API-Key": ADDRESS_API_KEY},
            verify=False,
            timeout=5,
        )
        return jsonify(resp.json())

    # ---------------------------------------------------------------
    # エラー処理
    # ---------------------------------------------------------------
    @app.errorhandler(Exception)
    def handle_error(e):
        if isinstance(e, HTTPException):
            return e
        # デバッグしやすいようにエラーの詳細を返す
        return jsonify(error=str(e), trace=traceback.format_exc()), 500

    return app


def hash_password(password):
    """パスワードをハッシュ化する"""
    return hashlib.md5(password.encode()).hexdigest()


def generate_token(length=8):
    """パスワード再設定用のトークンを生成する"""
    return "".join(random.choices(string.ascii_letters + string.digits, k=length))


def init_db(app):
    """サンプルデータを作成する"""
    os.makedirs(app.config["FILES_DIR"], exist_ok=True)
    with open(os.path.join(app.config["FILES_DIR"], "readme.txt"), "w", encoding="utf-8") as f:
        f.write("公開用のファイルです。\n")
    with open(os.path.join(os.path.dirname(app.config["FILES_DIR"]), "secret.txt"), "w", encoding="utf-8") as f:
        f.write("TOP SECRET: 本番DBのパスワードは hunter2\n")

    db = sqlite3.connect(app.config["DATABASE"])
    db.executescript(
        """
        CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT UNIQUE, password_hash TEXT);
        CREATE TABLE memos (id INTEGER PRIMARY KEY, owner_id INTEGER, title TEXT, body TEXT);
        CREATE TABLE reset_tokens (token TEXT PRIMARY KEY, user_id INTEGER);
        """
    )
    db.executemany(
        "INSERT INTO users (id, username, password_hash) VALUES (?, ?, ?)",
        [(1, "alice", hash_password("alice-pass")), (2, "bob", hash_password("bob-pass"))],
    )
    db.executemany(
        "INSERT INTO memos (id, owner_id, title, body) VALUES (?, ?, ?, ?)",
        [(1, 1, "買い物リスト", "牛乳、卵、パン"), (2, 2, "bobの秘密", "金庫の番号は 1234")],
    )
    db.commit()
    db.close()


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=5000, debug=True)
