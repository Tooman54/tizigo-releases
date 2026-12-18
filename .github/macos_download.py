"""Обновляет только macOS в README после публикации готовой автономной версии."""
import hashlib
import json
import os
import plistlib
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path

BASE = "https://github.com/VelikSoft/tizigo-releases/releases"
TAG = re.compile(r"macos-v(\d+\.\d+\.\d+)-build-(\d+)")
SECTION = re.compile(r"^## macOS\n.*?(?=^## |\Z)", re.M | re.S)
VERSION = re.compile(r"^\*\*[^\n]*? (\d+\.\d+\.\d+) \((\d+)\)\*\*$", re.M)


def fetch(url, path):
    subprocess.run(["curl", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                    "--retry", "5", "--retry-all-errors", "--max-time", "180",
                    "-o", str(path), url], check=True)


def check_release(tag, version, build):
    filename = f"TiziGo-Mac-{version}-{build}-universal.zip"
    with tempfile.TemporaryDirectory() as tmp:
        package, sums = Path(tmp) / filename, Path(tmp) / "SHA256SUMS.txt"
        fetch(f"{BASE}/download/{tag}/{sums.name}", sums)
        fetch(f"{BASE}/download/{tag}/{filename}", package)
        with package.open("rb") as stream:
            sha = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                sha.update(chunk)
            digest = sha.hexdigest()
        if not re.search(rf"^{digest} +\*?{re.escape(filename)}$", sums.read_text(), re.M):
            raise ValueError("Контрольная сумма ZIP не совпадает")
        with zipfile.ZipFile(package) as archive:
            path = "TiziGo.app/Contents/Info.plist"
            if archive.namelist().count(path) != 1 or archive.getinfo(path).file_size > 1024**2:
                raise ValueError("Неправильная структура ZIP")
            info = plistlib.loads(archive.read(path))
            if (info["CFBundleIdentifier"], info["CFBundleShortVersionString"], info["CFBundleVersion"]) != (
                    "com.veliksoft.tizigo.standalone", version, build):
                raise ValueError("В ZIP другая редакция или версия TiziGo")
        print(tag, digest)


def update(section, version, build):
    if len(VERSION.findall(section)) != 1:
        raise ValueError("Не удалось определить версию macOS")
    old, number = VERSION.findall(section)[0]
    if int(number) >= int(build):
        return section
    if tuple(map(int, version.split("."))) < tuple(map(int, old.split("."))):
        raise ValueError("Версия ниже указанной на странице")
    previous, tag = f"macos-v{old}-build-{number}", f"macos-v{version}-build-{build}"
    old_url = f"{BASE}/download/{previous}/TiziGo-Mac-{old}-{number}-universal.zip"
    if section.count(old_url) != 1:
        raise ValueError("Ссылка и номер версии macOS расходятся")
    section = section.replace(f"{old} ({number})", f"{version} ({build})")
    section = section.replace(f"TiziGo-Mac-{old}-{number}-universal.zip", f"TiziGo-Mac-{version}-{build}-universal.zip")
    # Ранее общие ссылки под macOS вели на снятый выпуск с установщиками всех платформ.
    section = re.sub(r"/downloads-\d{4}-\d{2}-\d{2}(?=\)|/SHA256SUMS\.txt)", "/" + tag, section)
    return section.replace(previous, tag)


def main():
    release = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())["release"]
    tag = release["tag_name"]
    match = TAG.fullmatch(tag)
    if release["draft"] or release["prerelease"] or not match:
        return
    version, build = match.groups()
    changes = {}
    for page in Path(".").glob("README*.md"):
        text = page.read_text()
        new, count = SECTION.subn(lambda m: update(m[0], version, build), text)
        if count != (1 if page.name == "README.md" else 2):
            raise ValueError(f"Проверить разделы macOS в {page}")
        if text != new:
            changes[page] = new
    if not changes:
        return
    check_release(tag, version, build)
    for page, new in changes.items():
        page.write_text(new)
    print("Страниц обновлено", len(changes))


if __name__ == "__main__":
    main()
