# Definition of Done

A stranger can check this app from the project root. All commands run from the project root.

## 1. Prepare

- [ ] Python 3.11 or newer is installed. Check: `python3 --version`.
- [ ] Create a virtual environment and install dependencies:

  ```
  python3 -m venv .venv
  source .venv/bin/activate
  pip install -r requirements.txt
  ```

- [ ] Create the admin password hash:

  ```
  python hash_password.py
  ```

  Type a password twice. Copy the printed `ADMIN_PASSWORD_HASH=...` line.

- [ ] Create `.env` from the example and put the username and hash in it:

  ```
  cp .env.example .env
  ```

  Edit `.env`:

  ```
  ADMIN_USERNAME=admin
  ADMIN_PASSWORD_HASH=<printed hash>
  ```

  Do not commit `.env`. It is listed in `.gitignore`.

## 2. Run

- [ ] Start the server:

  ```
  ./start.sh
  ```

- [ ] Open http://127.0.0.1:8000. The visitor sees "Posts" and "No posts yet." on a fresh database.
- [ ] Stop the server with Ctrl+C.

## 3. Test

- [ ] Run the tests:

  ```
  python -m pytest -q
  ```

- [ ] See `15 passed`. The tests use a temporary SQLite database per test.

## 4. Verify the app by hand

- [ ] Visitor: GET / shows the list and no admin link. GET /post/1 shows the full body with paragraphs separated by blank lines.
- [ ] Admin: GET /admin while logged out redirects to /admin/login. Log in with the configured username and password. The login page shows no error.
- [ ] Admin: the header shows an "Admin" link only when the session is active. A visitor page has no admin link.
- [ ] Admin: create a post with a title and two paragraphs. The visitor list shows it newest first. The post page shows both paragraphs.
- [ ] Admin: edit the post. The visitor sees the new title and body.
- [ ] Admin: delete the post. The visitor gets 404 and the list no longer shows it.
- [ ] Admin: log out. GET /admin redirects to /admin/login. A write request returns 401.
- [ ] Security: POST /api/posts without a session returns 401 and changes nothing. POST /admin/posts without a session returns 401 and changes nothing.
- [ ] Security: a wrong password and a wrong username both return 401 with the same generic message "Invalid username or password."
- [ ] Security: the session cookie has the HttpOnly flag.

## 5. Definition of done

- [ ] The server starts with `./start.sh`.
- [ ] The visitor sees the post list.
- [ ] The admin logs in with the configured credentials.
- [ ] The admin creates a post.
- [ ] The admin logs out.
- [ ] The visitor sees that post with its full body.
- [ ] A visitor cannot create a post through the API or the HTML form.
- [ ] `python -m pytest -q` passes with at least 10 tests.