import os
import sys
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context

# app/ をimportパスに追加(models.py, config.pyを読み込むため)
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import settings  # noqa: E402
from models import Base  # noqa: E402

# Alembic Config オブジェクト。alembic.iniの値にアクセスできる。
config = context.config

# config.py の Settings(.envファイルを読み込み済み)からDATABASE_URLを設定する。
# 以前はos.environを直接見ていたが、それだと.envファイルの内容が
# シェルの環境変数にexportされていない限り読み込まれず、
# sqlalchemy.urlが空のままになってしまっていた。
config.set_main_option("sqlalchemy.url", settings.sqlalchemy_database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# autogenerate(モデル差分検出)のためにメタデータを渡す
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """SQLを生成するだけで実際には接続しないモード。"""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """実際にDBに接続してマイグレーションを実行するモード。"""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
