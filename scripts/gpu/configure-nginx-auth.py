import re
import shutil
from datetime import datetime
from pathlib import Path

path = Path("/etc/nginx/sites-available/studio.fynlop.com")
original_text = path.read_text()
text = original_text
marker = "    server_name studio.fynlop.com;\n"
block = """    location = /auth/verify {
        internal;
        proxy_pass http://127.0.0.1:7899/auth/verify;
        proxy_set_header Authorization $http_authorization;
    }

    location = /auth/login {
        proxy_pass http://127.0.0.1:7899/auth/login;
        proxy_set_header Host $host;
    }

    location /api/manage/ {
        auth_request /auth/verify;
        error_page 401 =302 /auth/login?return=$scheme://$host$request_uri;
        proxy_pass http://127.0.0.1:7899/api/manage/;
        proxy_http_version 1.1;
        proxy_set_header Authorization $http_authorization;
        proxy_set_header Host $host;
    }

"""
if marker in text and "location = /auth/verify" not in text:
    text = text.replace(marker, marker + block, 1)
asset_fallback = """    location ^~ /assets/ {
        auth_basic "Fynlop AI Studio";
        auth_basic_user_file /etc/nginx/.htpasswd;
        proxy_pass http://127.0.0.1:7873/assets/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }

"""
if "location ^~ /assets/" not in text:
    text = text.replace("    location = / {\n", asset_fallback + "    location = / {\n", 1)
verify_proxy = "        proxy_pass http://127.0.0.1:7899/auth/verify;\n"
if verify_proxy in text and "        proxy_http_version 1.1;\n" not in text[text.index("    location = /auth/verify"):text.index("    location = /auth/verify")+500]:
    text = text.replace(
        verify_proxy,
        verify_proxy + "        proxy_http_version 1.1;\n",
        1,
    )
if verify_proxy in text and "        proxy_set_header Authorization $http_authorization;\n" not in text:
    text = text.replace(
        verify_proxy,
        verify_proxy + "        proxy_set_header Authorization $http_authorization;\n",
        1,
    )
manage_marker = "    location = /auth/login {\n"
manage_location = """    location /api/manage/ {
        auth_request /auth/verify;
        proxy_pass http://127.0.0.1:7899/api/manage/;
        proxy_set_header Authorization $http_authorization;
        proxy_set_header Host $host;
    }

"""
if "location /api/manage/" not in text:
    auth_login_end = "    }\n\n"
    if manage_marker in text:
        start = text.index(manage_marker)
        end = text.index(auth_login_end, start) + len(auth_login_end)
        text = text[:end] + manage_location + text[end:]
text = text.replace("        error_page 401 =302 /auth/login?return=$scheme://$host$request_uri;\n", "", 1)
text = text.replace("        auth_request /auth/verify;\n", "", 1)
manage_proxy = "        proxy_pass http://127.0.0.1:7899/api/manage/;\n"
text = text.replace("        proxy_pass http://127.0.0.1:7899/api/manage/;\n", "        proxy_pass http://127.0.0.1:7899;\n", 1)
if manage_proxy in text and "        proxy_http_version 1.1;\n" not in text[text.index("    location /api/manage/"):text.index("    location /api/manage/")+400]:
    text = text.replace(manage_proxy, manage_proxy + "        proxy_http_version 1.1;\n", 1)
media_locations = """    location ^~ /api/manage/media {
        proxy_pass http://127.0.0.1:7899;
        proxy_http_version 1.1;
        proxy_set_header Authorization $http_authorization;
        proxy_set_header Host $host;
    }

    location = /api/manage/storage {
        proxy_pass http://127.0.0.1:7899;
        proxy_http_version 1.1;
        proxy_set_header Authorization $http_authorization;
        proxy_set_header Host $host;
    }

"""
if "location ^~ /api/manage/media" not in text:
    manage_marker = "    location /api/manage/ {\n"
    if manage_marker in text:
        text = text.replace(manage_marker, media_locations + manage_marker, 1)

voice_locations = """    location /singing-separate/ {
        auth_request /auth/verify;
        proxy_pass http://127.0.0.1:7873/singing-separate/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        client_max_body_size 1G;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
    }

    location /speech-separate/ {
        auth_request /auth/verify;
        proxy_pass http://127.0.0.1:7872/speech-separate/;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        client_max_body_size 1G;
        proxy_read_timeout 3600s;
        proxy_send_timeout 3600s;
    }

"""
if "location /singing-separate/" not in text and "location /speech-separate/" not in text:
    insertion_marker = "    location /"
    if insertion_marker in text:
        text = text.replace(insertion_marker, voice_locations, 1)

application_routes = {
    "/voice/": "/voice",
    "/audiogen/": "/audiogen",
    "/musicgen/": "/musicgen",
    "/comfyui/": "/comfyui",
    "/music/": "/music",
    "/write/": "/write",
    "/separate/": "/separate",
    "/singing-separate/": "/singing-separate",
    "/speech-separate/": "/speech-separate",
    "/tts/": "/tts",
}
for route, prefix in application_routes.items():
    pattern = re.compile(
        rf"(?ms)^([ \t]*location {re.escape(route)} \{{)(.*?)(^[ \t]*\}})"
    )
    match = pattern.search(text)
    if not match:
        continue
    body = re.sub(
        r"(?m)^[ \t]*proxy_set_header (?:Host|X-Forwarded-Host|X-Forwarded-Proto|X-Forwarded-For|X-Forwarded-Prefix) [^;]+;\s*",
        "",
        match.group(2),
    )
    headers = (
        "        proxy_set_header Host $host;\n"
        "        proxy_set_header X-Forwarded-Host $host;\n"
        "        proxy_set_header X-Forwarded-Proto $scheme;\n"
        "        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;\n"
        f"        proxy_set_header X-Forwarded-Prefix {prefix};\n"
        "        proxy_set_header Accept-Encoding \"\";\n"
    )
    asset_rewrites = (
        "        sub_filter_types text/css application/javascript text/javascript application/json;\n"
        "        sub_filter_once off;\n"
        f"        sub_filter '\"/assets/' '\"{prefix}/assets/';\n"
        f"        sub_filter \"'/assets/\" \"'{prefix}/assets/\";\n"
        f"        sub_filter '\"./assets/' '\"{prefix}/assets/';\n"
        f"        sub_filter \"'./assets/\" \"'{prefix}/assets/\";\n"
        f"        sub_filter 'url(/assets/' 'url({prefix}/assets/';\n"
        f"        sub_filter 'url(\"/assets/' 'url(\"{prefix}/assets/';\n"
        f"        sub_filter \"url('/assets/\" \"url('{prefix}/assets/\";\n"
        f"        sub_filter 'https://studio.fynlop.com/assets/' 'https://studio.fynlop.com{prefix}/assets/';\n"
        f"        sub_filter 'http://studio.fynlop.com/assets/' 'http://studio.fynlop.com{prefix}/assets/';\n"
    )
    updated = f"{match.group(1)}{body.rstrip()}\n{headers}{asset_rewrites}{match.group(3)}"
    text = text[:match.start()] + updated + text[match.end():]

if text != original_text:
    backup = path.with_name(f"{path.name}.bak-{datetime.now().strftime('%Y%m%d%H%M%S')}")
    shutil.copy2(path, backup)
    path.write_text(text)
