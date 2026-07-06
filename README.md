Nightcap - 趣味コミュニティ型SNS
音楽・ウイスキー・麻雀・動画鑑賞など、趣味カテゴリ別のタイムラインを持つSNS。
「お気に入りの公開」「インプレゾンビ対策(trust_score)」を差別化ポイントとする。
1. 前提条件

Python 3.11以上
PostgreSQL 14以上
メール送信を試す場合: SMTPアカウント(Gmailのアプリパスワード等)またはSendGridのAPIキー

2. セットアップ手順
2-1. リポジトリを取得
git clone https://github.com/Rio-Sunaga/sns.git
cd sns
2-2. PostgreSQLの準備
brew install postgresql@16
brew services start postgresql@16
createdb sns_db
2-3. Python環境の準備
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
2-4. 環境変数(.env)の設定
.envは.gitignoreで除外されているので、各自で新規作成する(既存の.envを共有しない)。
cp .env.example .env
.envを開き、以下を編集する:

DATABASE_URL : PostgreSQLの接続情報。例: postgresql+psycopg://localhost:5432/sns_db
SECRET_KEY : JWT署名用の秘密鍵。python -c "import secrets; print(secrets.token_urlsafe(32))" で生成
EMAIL_BACKEND : smtp または sendgrid
SMTP_* または SENDGRID_API_KEY : 使うメール送信方法に応じて設定
API_BASE_URL : このAPIサーバー自身のURL。メール内リンク(認証・パスワードリセット)の組み立てに使用。ローカルならhttp://localhost:8000

2-5. マイグレーションの実行
alembic upgrade head
0001〜0005が順に適用され、固定カテゴリ(音楽/ウイスキー/麻雀/動画鑑賞)のseedデータも投入される。
2-6. サーバー起動
uvicorn main:app --reload
http://localhost:8000/docs でSwagger UIが見られる。
2-7. フロントエンドを開く
frontend/index.html をブラウザで直接開く(ダブルクリック、または open frontend/index.html)。
バックエンドが起動していれば、そのままタイムラインが表示される。
3. ディレクトリ構成(実際のリポジトリ構成)
sns/

main.py : FastAPIエントリーポイント・ルーター登録
config.py : 環境変数設定(.env読み込み)
database.py : DB接続・セッション管理
deps.py : 共通の依存性(get_current_user等)
security.py : パスワードハッシュ(bcrypt)・JWT発行/検証
models.py : SQLAlchemyモデル
requirements.txt
.env.example
alembic.ini
alembic/ : env.py, versions/(0001〜0005のマイグレーション)
frontend/index.html : フロントエンド一式(単一HTMLファイル)
schemas/ : auth.py, user.py, post.py, category.py, favorite.py, follow.py, rating.py, report.py
services/ : auth.py, refresh_token.py, email.py, avatar.py, trust_score.py, post_limit.py, rating.py, report.py, follow.py, favorite.py, timeline.py, pagination.py
routers/ : auth.py, users.py, categories.py, posts.py, ratings.py, reports.py, favorites.py, follows.py, timeline.py

アップロードされたプロフィール画像は uploads/avatars/ に保存される(.gitignoreで除外済み)。
4. 実装済み機能

DBスキーマ: UUID主キー、固定4カテゴリ、投稿画像は最大4枚
認証: サインアップ→メール確認→ログインの流れ。メールアドレスのユーザー列挙対策済み。JWTアクセストークン(30分)+リフレッシュトークン(30日、使い捨てローテーション+盗用検知)
パスワードリセット: 列挙対策済み。メール内リンクから直接パスワードを再設定できる専用ページ(GET /auth/reset-password/{token})あり
trust_score: メール認証+5、通報(異なる100人到達)-2、誹謗中傷判定-2、低評価1000件ごとに-1。-10以下で投稿制限
低評価のクールダウン: 撤回後3日間は同じ投稿に再度低評価不可
お気に入り: デフォルト公開。他人の公開お気に入りが閲覧可能
タイムライン: 趣味カテゴリ別・フォロー中の2種類。カーソルページネーション。制限中ユーザーの投稿は非表示
投稿頻度制限: アカウント作成7日以内は24時間で20件まで
プロフィール画像: アップロード・表示対応(JPEG/PNG/WEBP、5MBまで)
フロントエンド: frontend/index.html(ダークテーマ、ログイン状態はlocalStorageで保持)

5. 未実装・今後の検討事項

本番デプロイ(現状はローカル実行のみ)
メール送信の到達性向上(SendGridのドメイン認証設定など)
通報の運営側レビュー画面(現状は閾値到達で完全自動)
投稿・タイムラインの全文検索
通知機能(フォローされた、コメントされた等)
ログイン試行回数の制限など、投稿頻度制限以外のレート制限
