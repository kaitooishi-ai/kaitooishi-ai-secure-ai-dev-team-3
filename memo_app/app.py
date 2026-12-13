"""
メモ共有アプリ

【研修用教材・講師用 answer ブランチ】第2回で見つけた16件をすべて直した版です。
main ブランチのコードと Files changed で見比べてください。

機能:
- ログイン / ログアウト
- パスワード再設定
- メモの取得・検索
- ファイルのダウンロード
- 郵便番号から住所を検索
"""
import logging
import os
import secrets
import sqlite3
import tempfile
import time
from functools import wraps

import requests
from flask import Flask, g, jsonify, request, session
from markupsafe import escape
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash, safe_join

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("memo_app")

# 住所検索APIの設定（キーは環境変数から読み込む：型A 34行目）
ADDRESS_API_URL = "https://api.example.com/v1/address"
ADDRESS_API_KEY = os.environ.get("ADDRESS_API_KEY", "")

MAX_LOGIN_FAILURES = 5        # 仕様1-3：5回続けて失敗したら
LOCK_SECONDS = 30 * 60        # 仕様1-3：30分間ログインできない
RESET_TOKEN_TTL = 30 * 60     # 仕様2-2：再設定URLは30分だけ有効


def create_app(test_config=None):
    app = Flask(__name__)
    app.json.ensure_ascii = False

    # データ保存用のディレクトリを作成
    base_dir = tempfile.mkdtemp(prefix="memo-app-")
    app.config.update(
        # 型A 44行目：鍵は環境変数から。なければ起動のたびに安全な乱数で作る
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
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
        db = get_db()

        # 仕様1-3：ロック中のアカウントは、パスワードが正しくても拒否する
        lock = db.execute(
            "SELECT locked_until FROM login_failures WHERE username = ?", (username,)
        ).fetchone()
        if lock is not None and lock["locked_until"] > time.time():
            logger.info("ログイン拒否（ロック中）: username=%s", safe_log(username))
            return jsonify(error="しばらくしてから再度お試しください"), 429

        # 型B 87行目：SQL は ? で値を別に渡す。パスワードはハッシュの照合関数で確かめる
        user = db.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?", (username,)
        ).fetchone()

        if user is None or not check_password_hash(user["password_hash"], password):
            record_login_failure(db, username)
            # 型B 91行目：改行を取り除いてから記録する
            logger.info("ログイン失敗: username=%s", safe_log(username))
            return jsonify(error="ユーザー名またはパスワードが違います"), 401

        db.execute("DELETE FROM login_failures WHERE username = ?", (username,))
        db.commit()
        session.clear()
        session["user_id"] = user["id"]
        logger.info("ログイン成功: username=%s", safe_log(username))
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

        # 型A 215行目：予測できない乱数でトークンを作る。仕様2-2：発行日時も保存する
        token = secrets.token_urlsafe(32)
        get_db().execute(
            "INSERT INTO reset_tokens (token, user_id, created_at) VALUES (?, ?, ?)",
            (token, user["id"], time.time()),
        )
        get_db().commit()
        # 実際にはメールで送信する
        return jsonify(message="再設定用のURLを送信しました", reset_url=f"/password-reset/{token}")

    @app.post("/password-reset/<token>")
    def reset_password(token):
        data = request.get_json(silent=True) or request.form
        new_password = data.get("new_password", "")
        db = get_db()
        row = db.execute(
            "SELECT user_id, created_at FROM reset_tokens WHERE token = ?", (token,)
        ).fetchone()
        # 仕様2-2：発行から30分を過ぎたURLは無効
        if row is None or time.time() - row["created_at"] > RESET_TOKEN_TTL:
            return jsonify(error="無効なURLです"), 400

        db.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (hash_password(new_password), row["user_id"]),
        )
        # 仕様2-3：一度使ったトークンは削除する
        db.execute("DELETE FROM reset_tokens WHERE token = ?", (token,))
        db.commit()
        return jsonify(message="パスワードを変更しました")

    # ---------------------------------------------------------------
    # メモ
    # ---------------------------------------------------------------
    @app.get("/memos/<int:memo_id>")
    @login_required
    def get_memo(memo_id):
        # 仕様3-2：ログイン中の人が持ち主のメモだけを取得（演習3で直す行）
        memo = get_db().execute(
            "SELECT id, owner_id, title, body FROM memos WHERE id = ? AND owner_id = ?",
            (memo_id, session["user_id"])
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
        # 型B 164行目：HTML に出す前に escape() で変換する
        items = "".join(f"<li>{escape(row['title'])}</li>" for row in rows)
        return f"<h1>「{escape(q)}」の検索結果</h1><ul>{items}</ul>"

    # ---------------------------------------------------------------
    # ファイル
    # ---------------------------------------------------------------
    @app.get("/files")
    @login_required
    def download_file():
        name = request.args.get("name", "")
        # 型B 174行目：safe_join で場所を確定し、公開フォルダの中か確かめる（仕様4-2）
        path = safe_join(app.config["FILES_DIR"], name)
        if path is None or not os.path.isfile(path):
            return jsonify(error="ファイルが見つかりません"), 404
        with open(path, encoding="utf-8") as f:
            return f.read(), 200, {"Content-Type": "text/plain; charset=utf-8"}

    # ---------------------------------------------------------------
    # 住所検索
    # ---------------------------------------------------------------
    @app.get("/address")
    @login_required
    def lookup_address():
        zipcode = request.args.get("zipcode", "")
        # 型A 190行目：証明書の検証は無効にしない（社内プロキシは CA 証明書を設定して対応する）
        resp = requests.get(
            ADDRESS_API_URL,
            params={"zipcode": zipcode},
            headers={"X-API-Key": ADDRESS_API_KEY},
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
        # 型A 203行目：詳細はサーバーのログにだけ残し、利用者には返さない
        logger.exception("予期しないエラー")
        return jsonify(error="サーバーでエラーが発生しました"), 500

    return app


def hash_password(password):
    """パスワードをハッシュ化する（型A 210行目：md5 ではなく scrypt）"""
    return generate_password_hash(password)


def safe_log(value):
    """ログに書く前に改行を取り除く（型B 91行目）"""
    return value.replace("\r", "\\r").replace("\n", "\\n")


def record_login_failure(db, username):
    """ログイン失敗の回数を数え、5回続いたら30分ロックする（仕様1-3）"""
    row = db.execute(
        "SELECT count FROM login_failures WHERE username = ?", (username,)
    ).fetchone()
    count = (row["count"] if row else 0) + 1
    locked_until = time.time() + LOCK_SECONDS if count >= MAX_LOGIN_FAILURES else 0
    db.execute(
        "INSERT OR REPLACE INTO login_failures (username, count, locked_until) VALUES (?, ?, ?)",
        (username, count, locked_until),
    )
    db.commit()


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
        CREATE TABLE reset_tokens (token TEXT PRIMARY KEY, user_id INTEGER, created_at REAL);
        CREATE TABLE login_failures (username TEXT PRIMARY KEY, count INTEGER, locked_until REAL);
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
    # 型A 247行目：デバッグモードを使わず、自分のPCからの接続だけを受け付ける
    create_app().run(host="127.0.0.1", port=5000, debug=False)
