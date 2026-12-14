from db import get_connection


def list_posts():
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, title, created_at FROM posts ORDER BY id DESC"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def get_post(post_id: int):
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id, title, body, created_at FROM posts WHERE id = ?",
            (post_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def create_post(title: str, body: str) -> int:
    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO posts (title, body) VALUES (?, ?)", (title, body)
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


def update_post(post_id: int, title: str, body: str) -> bool:
    conn = get_connection()
    try:
        cursor = conn.execute(
            "UPDATE posts SET title = ?, body = ? WHERE id = ?",
            (title, body, post_id),
        )
        conn.commit()
        return cursor.rowcount == 1
    finally:
        conn.close()


def delete_post(post_id: int) -> bool:
    conn = get_connection()
    try:
        cursor = conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))
        conn.commit()
        return cursor.rowcount == 1
    finally:
        conn.close()