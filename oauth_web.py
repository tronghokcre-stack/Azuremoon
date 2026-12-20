import os
import json
import secrets
from urllib.parse import urlencode
from aiohttp import web, ClientSession

CLIENT_ID = os.getenv("DISCORD_CLIENT_ID", "").strip()
CLIENT_SECRET = os.getenv("DISCORD_CLIENT_SECRET", "").strip()
REDIRECT_URI = os.getenv("DISCORD_REDIRECT_URI", "http://localhost:8080/auth/callback").strip()
PORT = int(os.getenv("PORT", "8080"))

DATA_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "oauth_profiles.json")
PENDING_STATES: dict[str, bool] = {}


def load_profiles() -> dict:
    if not os.path.exists(DATA_FILE):
        return {}
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_profiles(data: dict) -> None:
    tmp = f"{DATA_FILE}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, DATA_FILE)


HTML_HOME = """<!doctype html>
<html lang="vi">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Azure Moon · Kết nối Discord</title>
  <style>
    body { font-family: system-ui, sans-serif; background: #0f1115; color: #e6e8ec; display: grid; place-items: center; min-height: 100vh; margin: 0; }
    .card { width: 100%; max-width: 440px; background: #181b22; border: 1px solid #2a2f3a; border-radius: 14px; padding: 24px; }
    h1 { font-size: 20px; margin: 0 0 8px; }
    p { color: #a4acb9; font-size: 14px; line-height: 1.5; }
    a.btn { display: block; text-align: center; text-decoration: none; background: #5865f2; color: #fff; font-weight: 600; padding: 12px 16px; border-radius: 10px; margin-top: 16px; }
  </style>
</head>
<body>
  <div class="card">
    <h1>Kết nối tài khoản Discord</h1>
    <p>Đăng nhập chính thống qua OAuth2 để liên kết hồ sơ với hệ thống của bạn (không thu thập User Token).</p>
    <a class="btn" href="/login">Đăng nhập bằng Discord</a>
  </div>
</body>
</html>"""


async def handle_home(request: web.Request) -> web.Response:
    return web.Response(text=HTML_HOME, content_type="text/html")


async def handle_login(request: web.Request) -> web.Response:
    if not CLIENT_ID or not CLIENT_SECRET:
        return web.Response(text="Thiếu DISCORD_CLIENT_ID hoặc DISCORD_CLIENT_SECRET.", status=500)
    state = secrets.token_urlsafe(16)
    PENDING_STATES[state] = True
    params = urlencode({
        "client_id": CLIENT_ID,
        "response_type": "code",
        "redirect_uri": REDIRECT_URI,
        "scope": "identify",
        "state": state,
    })
    raise web.HTTPFound(f"https://discord.com/oauth2/authorize?{params}")


async def handle_callback(request: web.Request) -> web.Response:
    code = request.query.get("code", "")
    state = request.query.get("state", "")
    if not code or state not in PENDING_STATES:
        return web.Response(text="Phiên đăng nhập không hợp lệ hoặc đã hết hạn.", status=400)
    PENDING_STATES.pop(state, None)

    async with ClientSession() as session:
        async with session.post(
            "https://discord.com/api/oauth2/token",
            data={
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET,
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": REDIRECT_URI,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        ) as resp:
            if resp.status != 200:
                return web.Response(text="Không đổi được mã OAuth2.", status=400)
            token_data = await resp.json()

        access_token = token_data.get("access_token", "")
        async with session.get(
            "https://discord.com/api/v10/users/@me",
            headers={"Authorization": f"Bearer {access_token}"},
        ) as u_resp:
            if u_resp.status != 200:
                return web.Response(text="Không lấy được thông tin hồ sơ Discord.", status=400)
            user = await u_resp.json()

    uid = str(user.get("id", ""))
    username = str(user.get("username", "Unknown"))
    profiles = load_profiles()
    profiles[uid] = {"id": uid, "username": username}
    save_profiles(profiles)

    html = (
        f"<!doctype html><html lang='vi'><body style='font-family:system-ui;background:#0f1115;color:#e6e8ec;padding:32px'>"
        f"<h2>Đã kết nối thành công</h2><p>Tài khoản: <b>{username}</b> (<code>{uid}</code>)</p>"
        f"<p>Bạn có thể quay lại Discord.</p></body></html>"
    )
    return web.Response(text=html, content_type="text/html")


app = web.Application()
app.router.add_get("/", handle_home)
app.router.add_get("/login", handle_login)
app.router.add_get("/auth/callback", handle_callback)

if __name__ == "__main__":
    web.run_app(app, host="0.0.0.0", port=PORT)
