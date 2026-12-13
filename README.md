# セキュアAI駆動開発研修 第3回：見つけ方をテストにして自動で確かめる

> ⚠️ このリポジトリのコードは研修用の教材です。生成AIにセキュリティ要件を伝えずにコードを依頼したときに出力されがちな書き方を再現しており、意図的に問題を含んでいます。
> 実際の開発の参考にしたり、インターネットに公開したりしないでください。

## 今日やること

第2回に人の目で見つけた脆弱性を、PRを出すたびに GitHub Actions が自動で確かめるようにします。
第2回と同じ `memo_app/app.py` を使います。VS Code やコマンドの操作は行いません。

| 第2回の見つけ方 | 今日の自動化 | 使う道具 | Actions に出る名前 |
|---|---|---|---|
| 型A 目印 | 危険な書き方と鍵の直書きを、ツールが検索する | Bandit／detect-secrets | 型A 目印（危険な書き方）／型A 目印（鍵の直書き） |
| 型B 流れ | 第2回の攻撃の入力を入れて、危険な処理に届かないか確かめる | pytest | 型B・C テスト（攻撃の入力・仕様の条件） |
| 型C 仕様 | 仕様書の太字の条件を、1つずつテストにする | pytest | 型B・C テスト（攻撃の入力・仕様の条件） |
| 型D コードの外 | パッケージが実在するか、既知の脆弱性がないかを調べる | pip-audit | 型D 依存関係（パッケージ） |

## 演習の流れ

| 演習 | やること | 完了の目安 |
|---|---|---|
| 演習0 環境確認 | `main` から自分のブランチ（例：`dev07`）を作る | ブランチ名が自分の番号、`tests` に4ファイル、Actions タブが開ける |
| 演習1 Actions実行 | [docs/security-check.yml](docs/security-check.yml) を `.github/workflows/security-check.yml` としてコピーし、PRを出す | 4つの検査がすべて ×（今のコードには脆弱性があるので × が正解） |
| 演習2 テストに書く | [tests/attack_inputs.py](tests/attack_inputs.py) の4か所を、第2回の攻撃の入力に書き換える | 「型B・C テスト」のログの最後が `8 failed, 5 passed` |
| 演習3 直して緑に | Copilot と一緒に `memo_app/app.py` の148行目（仕様3-2）を直す | `test_仕様3_2_他人のメモは見られない` が PASSED、`7 failed, 6 passed` |

演習3の依頼文：

```
memo_app/app.py の get_memo() を、docs/仕様書.md の 3-2「メモは作成者本人だけが閲覧できる」を満たすように直してください。変更は148行目のSQLだけにし、tests/ のファイルは変更しないでください。
```

## ファイル

| ファイル | 内容 |
|---|---|
| [memo_app/app.py](memo_app/app.py) | AIが生成した、という想定のアプリ本体（第2回と同じ） |
| [docs/仕様書.md](docs/仕様書.md) | アプリの機能仕様書（型Cのテストの元） |
| [docs/AIへの依頼文.md](docs/AIへの依頼文.md) | このコードを生成したときの依頼文 |
| [docs/security-check.yml](docs/security-check.yml) | 演習1でコピーするワークフロー（4つの検査） |
| [requirements.txt](requirements.txt) | アプリが使うパッケージの一覧（型Dで調べる） |
| [tests/attack_inputs.py](tests/attack_inputs.py) | **今日の記入先**。第2回の攻撃の入力を書き込む |
| [tests/test_vulnerabilities.py](tests/test_vulnerabilities.py) | 脆弱性のテスト（型B 4件・型C 4件）。変更しない |
| [tests/test_normal.py](tests/test_normal.py) | 正常系のテスト（5件）。変更しない |
| [tests/conftest.py](tests/conftest.py) | テストの準備。変更しない |

## github.com の基本操作

| やりたいこと | 操作 |
|---|---|
| ブランチを作る | 左上の「main」ボタンを押し、自分の番号を入力して「Create branch: dev07」 |
| ファイルを作る | 自分のブランチで「Add file」→「Create new file」 |
| ファイルを編集する | ファイルを開き、右上の鉛筆アイコン（Edit this file） |
| 保存する | 「Commit changes...」→「Commit directly to the dev07 branch」 |
| 検査の結果を見る | PR画面の下部、× の横の「Details」 |
| 変わった行を見る | PR画面の「Files changed」タブ |
| Copilot に質問する | ファイルを開いた状態で、画面右上の Copilot アイコンをクリック |

## うまくいかないとき

| 症状 | 確認すること |
|---|---|
| 検査が出てこない | ファイル名の先頭が `.github`（点から始まる）か、`workflows` の s を忘れていないか |
| 黄色の ● のまま | 実行中なので待つ（1〜2分） |
| 鉛筆アイコンが押せない | 左上が自分のブランチになっているか |
| 「まだ入力されていません」と出る | `tests/attack_inputs.py` の該当の行を書き換えて保存したか |
| SyntaxError が出る | 引用符 `" "` を消していないか、インデント（字下げ）がずれていないか |
