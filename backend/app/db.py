import sqlite3
from pathlib import Path

import bcrypt
import click
from flask import current_app, g
from flask.cli import with_appcontext


def get_db():
    if "db" not in g:
        database = Path(current_app.config["DATABASE"])
        g.db = sqlite3.connect(database.as_uri() + "?mode=rw", uri=True)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(error=None):
    database = g.pop("db", None)
    if database is not None:
        database.close()


@click.command("init-db")
@with_appcontext
def init_db_command():
    """创建用户表，保留已有用户和数据。"""
    database_path = Path(current_app.config["DATABASE"])
    database_path.parent.mkdir(parents=True, exist_ok=True)
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    connection = sqlite3.connect(database_path)
    try:
        with connection:
            connection.executescript(schema)
    finally:
        connection.close()
    click.echo(f"用户数据库已初始化：{database_path}")


@click.command("create-user")
@click.option("--username", prompt="用户名")
@click.option("--role", type=click.Choice(["query", "uni", "edu"]), prompt="角色")
@click.password_option(prompt="密码", confirmation_prompt="再次输入密码")
@with_appcontext
def create_user_command(username, role, password):
    """交互创建用户，以 bcrypt 摘要保存密码。"""
    username = username.strip()
    if not username or len(username) > 64:
        raise click.ClickException("用户名长度须为 1 至 64 个字符。")
    password_bytes = password.encode("utf-8")
    if len(password) < 8 or len(password_bytes) > 72:
        raise click.ClickException("密码至少 8 个字符，UTF-8 编码后不能超过 72 字节。")
    password_hash = bcrypt.hashpw(password_bytes, bcrypt.gensalt())
    try:
        database = get_db()
        with database:
            database.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                (username, password_hash, role),
            )
    except sqlite3.IntegrityError as error:
        raise click.ClickException("用户创建失败，请检查用户名是否已存在。") from error
    except sqlite3.OperationalError as error:
        raise click.ClickException("无法访问用户数据库，请先执行 flask --app app init-db。") from error
    click.echo(f"已创建用户：{username}，角色：{role}")


def init_app(app):
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    app.cli.add_command(create_user_command)
