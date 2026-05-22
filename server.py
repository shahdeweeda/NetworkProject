import socket
import os
import hashlib
import random
import time

HOST = "0.0.0.0"
PORT = 8099

sessions = {}
DATA_FILE = "data.txt"


# ----------------- USER DB -----------------
def load_users():
    users = {}
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if ":" in line:
                    u, h = line.split(":", 1)
                    users[u] = h
    return users


def save_user(username, password_hash):
    with open(DATA_FILE, "a", encoding="utf-8") as f:
        f.write(f"{username}:{password_hash}\n")


# ----------------- COOKIES and SESSIONS -----------------
def generate_session():
    return str(random.randint(100000, 999999)) + str(int(time.time()))


def parse_cookie(headers):
    cookie_dict = {}
    for h in headers:
        if h.startswith("Cookie:"):
            parts = h.replace("Cookie:", "").split(";")
            for p in parts:
                if "=" in p:
                    k, v = p.strip().split("=", 1)
                    cookie_dict[k] = v
    return cookie_dict


def user_language(headers):
    cookies = parse_cookie(headers)
    return cookies.get("lang", "en")  # default English


def is_logged_in(headers):
    cookies = parse_cookie(headers)
    sid = cookies.get("session", "")
    return sid in sessions


# ----------------- RESPONSE assist -----------------
def send_response(conn, body,
                  status="200 OK",
                  content_type="text/html; charset=utf-8",
                  extra_headers=""):
    if isinstance(body, str):
        body = body.encode("utf-8")

    header = f"HTTP/1.1 {status}\r\n"
    header += f"Content-Type: {content_type}\r\n"
    header += f"Content-Length: {len(body)}\r\n"
    if extra_headers:
        header += extra_headers
    header += "\r\n"

    conn.sendall(header.encode() + body)


def serve_file(path, conn, extra_headers=""):
    if not os.path.exists(path):
        return False

    ext = path.split(".")[-1].lower()
    mime = {
        "html": "text/html; charset=utf-8",
        "css": "text/css; charset=utf-8",
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg"
    }.get(ext, "text/plain; charset=utf-8")

    with open(path, "rb") as f:
        body = f.read()

    send_response(conn, body, content_type=mime, extra_headers=extra_headers)
    return True


def parse_form(body):
    data = {}
    for part in body.split("&"):
        if "=" in part:
            k, v = part.split("=", 1)
            data[k] = v
    return data


# ----------------- REGISTER / LOGIN -----------------
def handle_register(form, conn, users, lang):
    username = form.get("username", "").strip()
    password = form.get("password", "")

    if username in users:
        msg = ("<h3>User already exists</h3>"
               if lang == "en"
               else "<h3>المستخدم موجود مسبقاً</h3>")
        send_response(conn, msg)
        return

    password_hash = hashlib.sha256(password.encode()).hexdigest()
    save_user(username, password_hash)

    if lang == "en":
        msg = "<h3>Registration successful! <a href='/login.html'>Login</a></h3>"
    else:
        msg = "<h3>تم إنشاء الحساب بنجاح! <a href='/login_ar.html'>تسجيل الدخول</a></h3>"

    send_response(conn, msg)


def handle_login(form, conn, users, lang):
    username = form.get("username", "").strip()
    password = form.get("password", "")
    password_hash = hashlib.sha256(password.encode()).hexdigest()

    if username not in users or users[username] != password_hash:
        msg = ("<h3>Invalid username or password</h3>"
               if lang == "en"
               else "<h3>اسم المستخدم أو كلمة المرور غير صحيحة</h3>")
        send_response(conn, msg)
        return

    # create session
    session_id = generate_session()
    sessions[session_id] = username

    extra = (
        f"Set-Cookie: session={session_id}; HttpOnly\r\n"
        f"Set-Cookie: lang={lang}\r\n"
    )

    page = "protected.html" if lang == "en" else "protected_ar.html"
    serve_file(page, conn, extra_headers=extra)

def ip_kind(ip):
    if ip.startswith("127."):
        return "Loopback (Localhost)"
    if ip.startswith("192.168.") or ip.startswith("10.") or ip.startswith("172."):
        return "Private IP"
    return "Public IP"


# ----------------- MAIN REQUEST assest -----------------
def handle_client(conn, addr):
    request = conn.recv(4096).decode(errors="ignore")
    if not request:
        conn.close()
        return

    print("----- REQUEST START -----")
    print(request)
    print("----- REQUEST END -----\n")

    lines = request.split("\r\n")
    first_line = lines[0]
    headers = lines[1:]

    try:
        method, path, _ = first_line.split(" ")
    except ValueError:
        conn.close()
        return

    lang = user_language(headers)
    logged = is_logged_in(headers)

    # -------------- LOGOUT --------------
    if path == "/logout":
        cookies = parse_cookie(headers)
        sid = cookies.get("session", "")
        if sid in sessions:
            del sessions[sid]

        location = "/main_ar.html" if lang == "ar" else "/main_en.html"
        extra = (
            f"Location: {location}\r\n"
            "Set-Cookie: session=; Max-Age=0\r\n"
        )
        send_response(conn, "", status="302 Found", extra_headers=extra)
        return

    # -------------- LANGUAGE SWITCH SHORTCUTS --------------
    if path == "/ar":
        serve_file("main_ar.html", conn,
                   extra_headers="Set-Cookie: lang=ar\r\n")
        return

    if path == "/en":
        serve_file("main_en.html", conn,
                   extra_headers="Set-Cookie: lang=en\r\n")
        return

    # -------------- REDIRECTS --------------
    if path == "/cf":
        send_response(conn, "", status="307 Temporary Redirect",
                      extra_headers="Location: https://www.cloudflare.com\r\n")
        return

    if path == "/chat":
        send_response(conn, "", status="307 Temporary Redirect",
                      extra_headers="Location: https://chat.openai.com\r\n")
        return

    if path == "/rt":
        send_response(conn, "", status="307 Temporary Redirect",
                      extra_headers="Location: https://ritaj.birzeit.edu\r\n")
        return

    # -------------- MAIN PAGES (public, but UI depends on login) --------------
    if path in ["/", "/index.html", "/main_en", "/main_en.html"]:
        page = "main_en_auth.html" if logged else "main_en.html"
        serve_file(page, conn, extra_headers="Set-Cookie: lang=en\r\n")
        return

    if path in ["/main_ar", "/main_ar.html"]:
        page = "main_ar_auth.html" if logged else "main_ar.html"
        serve_file(page, conn, extra_headers="Set-Cookie: lang=ar\r\n")
        return

    # -------------- REGISTER (POST) --------------
    if path in ["/register", "/register_ar"] and method == "POST":
        body = request.split("\r\n\r\n", 1)[1]
        form = parse_form(body)
        users = load_users()
        lang_here = "en" if path == "/register" else "ar"
        handle_register(form, conn, users, lang_here)
        return

    # -------------- LOGIN (POST) --------------
    if path in ["/login", "/login_ar"] and method == "POST":
        body = request.split("\r\n\r\n", 1)[1]
        form = parse_form(body)
        users = load_users()
        lang_here = "en" if path == "/login" else "ar"
        handle_login(form, conn, users, lang_here)
        return

    # -------------- PROTECTED PAGES (GET) --------------
    if path in ["/protected", "/protected.html"]:
        if not logged:
            send_response(conn, "<h3>Access denied. Please login.</h3>")
            return
        serve_file("protected.html", conn)
        return

    if path in ["/protected_ar", "/protected_ar.html"]:
        if not logged:
            send_response(conn, "<h3>الرجاء تسجيل الدخول للوصول إلى هذه الصفحة.</h3>")
            return
        serve_file("protected_ar.html", conn)
        return

    # -------------- STATIC FILES --------------
    local_path = path.lstrip("/")
    if serve_file(local_path, conn):
        return



    # -------------- 404 PAGE --------------
    ip, port = addr
    print(f"Visitor connected from IP: {ip}, Port: {port}")

    kind = ip_kind(ip)

    if lang == "en":
        not_found_html = f"""
        <html>
        <head><title>Error 404</title></head>
        <body>
            <h2 style='color:red;'>The file is not found</h2>

            <b>Students:</b>
            <ul>
                <li>Shahd Eweeda</li>
                <li>Mohammad Dawoud</li>
                <li>Eyas safi</li>
            </ul>

            <hr>
            <p><b>Client IP:</b> {ip}</p>
            <p><b>Client Port:</b> {port}</p>
            <p><b>IP Type:</b> {kind}</p>
            <p><b>Request Source:</b> This request was received from the above IP address.</p>
        </body>
        </html>
        """
    else:
        not_found_html = f"""
        <html lang='ar' dir='rtl'>
        <head><title>خطأ 404</title></head>
        <body>
            <h2 style='color:red;'>الملف غير موجود</h2>

            <b>الطلاب:</b>
            <ul>
                <li>شهد عويضة – 1220560</li>
                <li>محمد داوود </li>
                <li>اياس صافي</li>
            </ul>

            <hr>
            <p><b>عنوان الـ IP:</b> {ip}</p>
            <p><b>منفذ العميل:</b> {port}</p>
            <p><b>نوع الـ IP:</b> {kind}</p>
            <p><b>مصدر الطلب:</b> تم استقبال الطلب من عنوان الـ IP أعلاه.</p>
        </body>
        </html>
        """

    send_response(conn, not_found_html, status="404 Not Found")


# ----------------- SERVER LOOP -----------------
def start_server():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind((HOST, PORT))
    s.listen(5)
    print(f"Webserver running on port {PORT}...")

    while True:
        conn, addr = s.accept()
        handle_client(conn, addr)
        conn.close()


if __name__ == "__main__":
    start_server()
