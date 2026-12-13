from pathlib import Path

path = Path("/etc/nginx/sites-available/studio.fynlop.com")
text = path.read_text()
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
path.write_text(text)
