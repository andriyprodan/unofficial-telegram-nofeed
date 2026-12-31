#!/usr/bin/env python3
"""Налаштовує код Telegram під власну збірку: назва, пакет, ключі API, підпис, одна архітектура.

Запуск: python3 configure.py <тека з кодом Telegram>. Усе інше береться зі змінних середовища.
Кожна заміна перевіряється: якщо Telegram щось перейменує, скрипт зупиниться, а не зробить збірку наполовину.
"""
import base64
import json
import os
import re
import sys
from pathlib import Path

root = Path(sys.argv[1]).resolve()


def env(name):
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"Не задано {name}")
    return value


def edit(path, *rules):
    """rules: (regex, заміна, скільки разів має знайтись; None означає «хоча б раз»)."""
    file = root / path
    text = file.read_text(encoding="utf-8")
    for pattern, replacement, expected in rules:
        text, found = re.subn(pattern, lambda m: replacement, text)
        if found == 0 or expected is not None and found != expected:
            sys.exit(f"{path}: «{pattern}» знайдено {found} разів, очікувалось {expected or 'хоча б 1'}")
    file.write_text(text, encoding="utf-8")


name, package, abi = env("APP_NAME"), env("APP_PACKAGE"), env("APP_ABI")
api_id, api_hash = env("TG_API_ID"), env("TG_API_HASH")
password = env("KEYSTORE_PASSWORD")

if not re.fullmatch(r"\d+", api_id):
    sys.exit("TG_API_ID має складатися лише з цифр")
if not re.fullmatch(r"[0-9a-f]{32}", api_hash):
    sys.exit("TG_API_HASH має бути з 32 символів 0-9a-f")
if not re.fullmatch(r"[A-Za-z0-9_.-]+", password):
    sys.exit("KEYSTORE_PASSWORD: лише латинські літери, цифри та символи _ . -")

# Ключі API
edit("TMessagesProj/src/main/java/org/telegram/messenger/BuildVars.java",
     (r"APP_ID = \d+;", f"APP_ID = {api_id};", 1),
     (r'APP_HASH = "[0-9a-f]+";', f'APP_HASH = "{api_hash}";', 1))

# Пакет і підпис
edit("gradle.properties",
     (r"(?m)^APP_PACKAGE=.*$", f"APP_PACKAGE={package}", 1),
     (r"(?m)^RELEASE_KEY_PASSWORD=.*$", f"RELEASE_KEY_PASSWORD={password}", 1),
     (r"(?m)^RELEASE_STORE_PASSWORD=.*$", f"RELEASE_STORE_PASSWORD={password}", 1),
     (r"(?m)^RELEASE_KEY_ALIAS=.*$", "RELEASE_KEY_ALIAS=nofeed", 1))
(root / "TMessagesProj/config/release.keystore").write_bytes(base64.b64decode(env("KEYSTORE_BASE64")))

# Одна архітектура замість чотирьох: збірка в рази коротша, APK менший
edit("TMessagesProj_App/build.gradle",
     (r'abiFilters "armeabi-v7a", "arm64-v8a", "x86", "x86_64"', f'abiFilters "{abi}"', 2))
edit("TMessagesProj/build.gradle",
     (r"defaultConfig \{\n        minSdk 23\n", f'defaultConfig {{\n        minSdk 23\n        ndk {{ abiFilters "{abi}" }}\n', 1))

# Назва
for manifest in (root / "TMessagesProj/config/release").glob("*.xml"):
    edit(manifest.relative_to(root), (r'android:label="@string/AppName"', f'android:label="{name}"', None))
for strings in (root / "TMessagesProj/src/main/res").glob("values*/strings.xml"):
    edit(strings.relative_to(root), (r'<string name="AppName">[^<]*</string>', f'<string name="AppName">{name}</string>', 1))
    # Перший екран: умови Telegram API (п. 2.2) вимагають сказати, що застосунок працює через Telegram API
    if 'name="Page1Message"' in strings.read_text(encoding="utf-8"):
        intro = "Неофіційний клієнт **Telegram** без каналів.\\nПрацює через Telegram API." if strings.parent.name == "values-uk" \
            else "Unofficial **Telegram** client without channels.\\nIt uses the Telegram API."
        edit(strings.relative_to(root),
             (r'<string name="Page1Title">[^<]*</string>', f'<string name="Page1Title">{name}</string>', 1),
             (r'<string name="Page1Message">[^<]*</string>', f'<string name="Page1Message">{intro}</string>', 1))

# Firebase: чужий проєкт прибираємо, лишаємо заглушку (повідомлення йдуть через власне з'єднання застосунку)
for path in ("TMessagesProj", "TMessagesProj_App"):
    file = root / path / "google-services.json"
    data = json.loads(file.read_text(encoding="utf-8"))
    template = json.dumps(data["client"][0])
    old_package = data["client"][0]["client_info"]["android_client_info"]["package_name"]
    data["client"].append(json.loads(template.replace(old_package, package)))
    data["project_info"] = {"project_number": "0", "project_id": "none", "storage_bucket": "none.appspot.com"}
    for client in data["client"]:
        client["client_info"]["mobilesdk_app_id"] = "1:0:android:0"
        client["oauth_client"] = []
        client["api_key"] = [{"current_key": "A" + "0" * 38}]
        client["services"] = {"appinvite_service": {"other_platform_oauth_client": []}}
    file.write_text(json.dumps(data, indent=2), encoding="utf-8")

print(f"Готово: {name} ({package}), {abi}")
