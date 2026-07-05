# 趣味コミュニティ型SNS - バックエンド(FastAPI)

音楽・ウイスキー・麻雀・動画鑑賞など、趣味カテゴリ別のタイムラインを持つSNSのバックエンド。
「お気に入りの公開」「インプレゾンビ対策(trust_score)」を差別化ポイントとする。

## 1. 前提条件

- Python 3.11以上
- PostgreSQL 14以上(ローカルにない場合はDockerでの起動例も後述)
- メール送信を試す場合: SMTPアカウント(Gmailのアプリパスワード等)またはSendGridのAPIキー

## 2. セットアップ手順

### 2-1. PostgreSQLの準備

ローカルに何もない場合、Dockerで起動するのが手軽:

```bash
docker run --name sns-postgres \
  -e POSTGRES_USER=user \
  -e POSTGRES_PASSWORD=password \
  -e POSTGRES_DB=sns_db \
  -p 5432:5432 -d postgres:16
```

### 2-2. Python環境の準備

```bash
cd app
python -m venv .venv
source .venv/bin/activate          # Windowsは .venv\Scripts\activate
pip install -r requirements.txt
```

### 2-3. 環境変数(.env)の設定

```bash
cp .env.example .env
```

`.env`を開き、最低限以下を編集する:

| 変数 | 説明 |
|---|---|
| `DATABASE_URL` | 2-1で用意したPostgreSQLの接続情報。Dockerの例なら `postgresql+psycopg://user:password@localhost:5432/sns_db` |
| `SECRET_KEY` | JWT署名用の秘密鍵。`python -c "import secrets; print(secrets.token_urlsafe(32))"` で生成して貼り付ける |
| `EMAIL_BACKEND` | `smtp` または `sendgrid`。開発中はメールが届かなくても`services/auth.py`の再送信ロジック自体は動くので、後回しでも可 |
| `SMTP_*` または `SENDGRID_API_KEY` | `EMAIL_BACKEND`に応じて設定 |
| `FRONTEND_BASE_URL` | メール内リンクの組み立てに使用。フロントエンドが無い開発中は `http://localhost:3000` のままでよい |

### 2-4. マイグレーションの実行

```bash
alembic upgrade head
```

`0001`〜`0005`まで5つのマイグレーションが順番に適用され、固定カテゴリ(音楽/ウイスキー/麻雀/動画鑑賞)のseedデータも投入される。

### 2-5. サーバー起動

```bash
uvicorn main:app --reload
```

起動後、`http://localhost:8000/docs` でSwagger UI(全エンドポイントの一覧・試し打ち)が見られる。

## 3. 動作確認(smoke test)

メール送信を設定していなくても、確認メール送信は失敗がログに出るだけでAPI自体は動く。
`EMAIL_BACKEND`を設定していない場合は、`services/email.py`の送信呼び出しがエラーになった旨がログに出るだけなので、
`POST /auth/verify-email/{token}`用のトークンは一旦DBやログから直接確認する想定で進めてよい。

```bash
# 1. サインアップ
curl -X POST http://localhost:8000/auth/signup \
  -H "Content-Type: application/json" \
  -d '{"email":"you@example.com","username":"testuser","password":"password123","display_name":"テストユーザー"}'
# -> {"message": "確認メールを送信しました(このメールアドレスが未登録の場合)"}

# 2. メール認証(メールが届かない場合は、送信ログや一時的にservices/auth.pyにprintを足して
#    verification_tokenを確認し、以下のURLに埋め込む)
curl -X POST http://localhost:8000/auth/verify-email/<token>

# 3. ログイン
curl -X POST http://localhost:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"you@example.com","password":"password123"}'
# -> {"access_token": "...", "refresh_token": "...", "token_type": "bearer"}

# 4. 投稿作成(access_tokenを使う)
curl -X POST http://localhost:8000/posts \
  -H "Authorization: Bearer <access_token>" \
  -H "Content-Type: application/json" \
  -d '{"content":"今日のウイスキーは最高だった","category_ids":[],"image_urls":[]}'

# 5. カテゴリ別タイムライン取得
curl http://localhost:8000/timeline/category/whiskey
```

`category_ids`には`hobby_categories`テーブルのUUIDを指定する必要がある。
起動直後にDBを直接見るか、`GET /timeline/category/whiskey`等を叩いて投稿と紐付け結果から確認するのが早い。

## 4. ディレクトリ構成

```
app/
├── main.py                     # FastAPIエントリーポイント・ルーター登録
├── config.py                    # 環境変数設定(.env読み込み)
├── database.py                   # DB接続・セッション管理
├── deps.py                        # 共通の依存性(get_current_user等)
├── security.py                     # パスワードハッシュ・JWT発行/検証
├── models.py                        # SQLAlchemyモデル
├── schemas/                          # Pydanticスキーマ
│   ├── auth.py                         # サインアップ/ログイン/リセット等
│   ├── user.py                          # ユーザー公開情報
│   ├── post.py                           # 投稿・タイムライン
│   ├── favorite.py
│   ├── follow.py
│   └── rating.py / report.py
├── services/                          # ビジネスロジック(サービス層)
│   ├── auth.py                          # サインアップ/ログイン/パスワードリセット
│   ├── refresh_token.py                  # リフレッシュトークンのローテーション
│   ├── email.py                           # メール送信(SMTP/SendGrid切り替え)
│   ├── trust_score.py                      # trust_score更新ロジック
│   ├── post_limit.py                        # 新規アカウントの投稿頻度制限
│   ├── rating.py                             # 高評価/低評価 + クールダウン
│   ├── report.py                              # 通報 + 閾値判定
│   ├── follow.py / favorite.py                 # フォロー・お気に入り
│   ├── timeline.py                              # タイムライン取得
│   └── pagination.py                             # カーソルページネーション
├── routers/                            # APIエンドポイント
│   ├── auth.py, users.py, posts.py, ratings.py,
│   │   reports.py, favorites.py, follows.py, timeline.py
├── alembic/                            # DBマイグレーション(0001〜0005)
├── alembic.ini
├── requirements.txt
├── .env.example
└── README.md
```

## 5. 実装済み機能(このプロジェクトで決めた仕様)

- **DBスキーマ**:UUID主キー、固定4カテゴリ(音楽/ウイスキー/麻雀/動画鑑賞)、投稿画像は最大4枚
- **認証**:サインアップ→メール確認→ログインの流れ。メールアドレスのユーザー列挙対策済み。JWTアクセストークン(30分)+リフレッシュトークン(30日、使い捨てローテーション+盗用検知)
- **パスワードリセット**:列挙対策済み。リセット成功で全端末を強制ログアウト
- **trust_score**:メール認証+5、通報(異なる100人到達)-2、誹謗中傷判定-2、低評価1000件ごとに-1。-10以下で投稿制限
- **低評価のクールダウン**:撤回後3日間は同じ投稿に再度低評価不可
- **お気に入り**:デフォルト公開。他人の公開お気に入りが閲覧可能
- **タイムライン**:趣味カテゴリ別・フォロー中の2種類。カーソルページネーション。制限中ユーザーの投稿は非表示
- **投稿頻度制限**:アカウント作成7日以内は24時間で20件まで

## 6. 未実装・今後の検討事項

- フロントエンド一式(このリポジトリはAPIのみ)
- メール送信の到達性向上(SendGridのドメイン認証設定など、運用時に別途必要)
- 通報の運営側レビュー画面(現状は閾値到達で完全自動)
- 投稿・タイムラインの全文検索
- 通知機能(フォローされた、コメントされた等)
- レート制限全般(現状は投稿頻度のみ。ログイン試行回数の制限などは未実装)
