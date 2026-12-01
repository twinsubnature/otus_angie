import argparse
from contextlib import closing
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sqlite3
from urllib.parse import urlsplit


def initialize(database):
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS posts (
                slug TEXT PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL
            )
        """)
        conn.execute(
            "INSERT OR IGNORE INTO posts VALUES (?, ?, ?)",
            ("angie", "Обратный прокси Angie", "Эта публикация загружена из SQLite."),
        )


def handler_for(database):
    class Handler(BaseHTTPRequestHandler):
        def respond(self, status, content, mime="text/plain"):
            body = content.encode()
            self.send_response(status)
            self.send_header("Content-Type", f"{mime}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Served-By", "python-sqlite")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlsplit(self.path).path
            with closing(sqlite3.connect(database)) as conn:
                if path == "/health":
                    conn.execute("SELECT COUNT(*) FROM posts").fetchone()
                    return self.respond(200, "ok\n")
                if path == "/":
                    posts = conn.execute("SELECT slug, title FROM posts ORDER BY slug")
                    content = "<ul>" + "".join(
                        f'<li><a href="/posts/{escape(slug)}">{escape(title)}</a></li>'
                        for slug, title in posts
                    ) + "</ul>"
                elif path.startswith("/posts/"):
                    post = conn.execute(
                        "SELECT title, body FROM posts WHERE slug = ?",
                        (path.removeprefix("/posts/"),),
                    ).fetchone()
                    if post is None:
                        return self.respond(404, "Публикация не найдена\n")
                    title, body = post
                    content = f"<h2>{escape(title)}</h2><p>{escape(body)}</p>"
                else:
                    return self.respond(404, "Страница не найдена\n")

            page = (
                '<!doctype html><html lang="ru"><meta charset="utf-8">'
                '<title>Публикации OTUS</title><link rel="stylesheet" href="/static/style.css">'
                '<main><h1><a href="/">Публикации OTUS</a></h1>'
                f"{content}</main></html>"
            )
            self.respond(200, page, "text/html")

    return Handler


def main():
    parser = argparse.ArgumentParser(description="Сайт публикаций OTUS")
    parser.add_argument("--database", required=True)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--bind", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=9082)
    publish = commands.add_parser("publish")
    publish.add_argument("slug")
    publish.add_argument("title")
    publish.add_argument("body")
    args = parser.parse_args()
    if args.command == "publish" and not (
        args.slug.isascii() and all(part.isalnum() for part in args.slug.split("-"))
    ):
        parser.error("slug должен состоять из букв ASCII, цифр и дефисов")

    initialize(args.database)
    if args.command == "publish":
        with closing(sqlite3.connect(args.database)) as conn, conn:
            conn.execute(
                """INSERT INTO posts VALUES (?, ?, ?)
                   ON CONFLICT(slug) DO UPDATE SET title = excluded.title, body = excluded.body""",
                (args.slug, args.title, args.body),
            )
        return

    with ThreadingHTTPServer((args.bind, args.port), handler_for(args.database)) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
