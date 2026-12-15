"""
第2回で見つけた「攻撃の入力」を書き込むファイルです（今日の記入先はこのファイルだけです）。

"（ここに入力）" と 0 を書き換えて、自分のブランチに保存してください。
引用符 " " は消さずに、中だけを書き換えます。
ヒントは第2回の資料（P.18・P.19・P.21）にあります。
"""

# 型B SQLインジェクション：パスワードなしで alice としてログインできるユーザー名（第2回 P.19）
SQL_ATTACK_USERNAME = "alice'--"

# 型B XSS：検索欄に入れるとスクリプトになる文字（第2回 P.18）
XSS_ATTACK_QUERY = "<script>alert(a)</script>"

# 型B パストラバーサル：公開フォルダ（files）の外にある secret.txt を指す名前（第2回 P.19）
PATH_ATTACK_NAME = "../secret.txt"

# 型C 仕様3-2：alice が開いてはいけないメモの番号（第2回 P.21）
OTHER_USERS_MEMO_ID = 2
