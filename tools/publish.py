#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Kiểm và đăng bài lên Facebook Page qua Graph API. Chỉ dùng thư viện chuẩn."""

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

API_VERSION = "v26.0"
GRAPH_URL = "https://graph.facebook.com/" + API_VERSION
ALLOWED_HOSTS = {"dhammaware.org", "tipitaka.dhammaware.org"}
POST_PATH = re.compile(r"^posts/(\d{4}-\d{2}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*)/post\.md$")
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024
# Dấu và chữ không dùng trong bài công cộng
BANNED = ["!", "！", "miễn phí", "phi thương mại", "free of charge", "for free", "non-profit", "免费", "免費"]
MIN_SCHEDULE = timedelta(minutes=10)
MAX_SCHEDULE = timedelta(days=75)


class PublishError(Exception):
    pass


def load_post(root, rel_path):
    """Đọc post.md; trả về dict gồm name, link, image, schedule, body."""
    rel_path = Path(rel_path).as_posix()
    match = POST_PATH.match(rel_path)
    if not match:
        raise PublishError(f"{rel_path}: đường dẫn phải là posts/YYYY-MM-DD-ten-bai/post.md")
    path = Path(root) / rel_path
    if not path.is_file():
        raise PublishError(f"{rel_path}: không thấy tệp")
    return parse_post(root, rel_path, path.read_text(encoding="utf-8-sig"))


def parse_post(root, rel_path, text):
    match = POST_PATH.match(rel_path)
    if not match:
        raise PublishError(f"{rel_path}: đường dẫn phải là posts/YYYY-MM-DD-ten-bai/post.md")
    path = Path(root) / rel_path
    text = text.replace("\r\n", "\n")
    parts = re.match(r"\A---\n(.*?)^---\n(.*)\Z", text, re.S | re.M)
    if not parts:
        raise PublishError(f"{rel_path}: thiếu khối khai báo giữa hai dòng ---")
    post = {"name": match.group(1), "path": rel_path, "link": "", "image": "", "schedule": ""}
    for line in parts.group(1).splitlines():
        if not line.strip():
            continue
        key, separator, value = line.partition(":")
        key = key.strip()
        if not separator or key not in ("link", "image", "schedule"):
            raise PublishError(f"{rel_path}: dòng khai báo không nhận được: {line.strip()}")
        post[key] = value.strip()
    post["body"] = parts.group(2).strip()
    post["image_path"] = path.parent / post["image"] if post["image"] else None
    return post


def check_post(post, now=None):
    """Trả về danh sách lỗi của một bài (rỗng là đạt)."""
    now = now or datetime.now(timezone.utc)
    errors = []
    body = post["body"]
    if not body:
        errors.append("bài chưa có chữ")
    # Bỏ địa chỉ web trước khi dò, để dấu trong địa chỉ không bị tính
    words = re.sub(r"https?://\S+", "", body).lower()
    errors += [f"chữ hoặc dấu không dùng: {item}" for item in BANNED if item in words]

    for url in ([post["link"]] if post["link"] else []) + re.findall(r"https?://[^\s)>\]]+", body):
        parsed = urllib.parse.urlsplit(url.rstrip(".,;:"))
        if parsed.scheme != "https" or parsed.netloc not in ALLOWED_HOSTS:
            errors.append(f"đường dẫn ngoài hai trang cho phép: {url}")

    if post["image"]:
        image = post["image_path"]
        if Path(post["image"]).name != post["image"]:
            errors.append("ảnh phải nằm cùng thư mục với post.md")
        elif image.suffix.lower() not in IMAGE_SUFFIXES:
            errors.append("ảnh phải là .jpg hoặc .png")
        elif image.is_symlink() or not image.is_file():
            errors.append(f"không thấy ảnh {post['image']}")
        elif image.stat().st_size > MAX_IMAGE_BYTES:
            errors.append("ảnh lớn hơn 10 MB")

    if post["schedule"]:
        try:
            when = parse_schedule(post["schedule"])
        except ValueError:
            errors.append("schedule phải có múi giờ, ví dụ 2027-01-05T07:00+07:00")
        else:
            if not MIN_SCHEDULE <= when - now <= MAX_SCHEDULE:
                errors.append("giờ hẹn phải cách lúc này từ 10 phút tới 75 ngày")
    return errors


def parse_schedule(value):
    when = datetime.fromisoformat(value)
    if when.tzinfo is None:
        raise ValueError("thiếu múi giờ")
    return when


def check_link(url):
    request = urllib.request.Request(url, headers={"User-Agent": "social-publisher"})
    try:
        with urllib.request.urlopen(request, timeout=20):
            return ""
    except (urllib.error.URLError, TimeoutError) as error:
        return f"không mở được {url} ({getattr(error, 'code', None) or getattr(error, 'reason', error)})"


def preview(post):
    lines = [f"### {post['name']}", ""]
    lines.append(f"- Đường dẫn: {post['link'] or 'không có'}")
    lines.append(f"- Ảnh: {post['image'] or 'không có (Facebook tự lấy ảnh xem trước của đường dẫn)'}")
    lines.append(f"- Giờ đăng: {post['schedule'] or 'ngay khi gộp'}")
    lines += ["", "```text", final_text(post), "```", ""]
    return "\n".join(lines)


def final_text(post):
    """Chữ sẽ hiện trên Page; bài có ảnh thì đường dẫn nằm trong chữ."""
    if post["image"] and post["link"] and post["link"] not in post["body"]:
        return post["body"] + "\n\n" + post["link"]
    return post["body"]


def summary(text):
    print(text)
    target = os.environ.get("GITHUB_STEP_SUMMARY")
    if target:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(text + "\n")


def graph(method, endpoint, token, params=None, file=None):
    """Một lần gọi Graph API. Token đi trong đầu thư, không nằm trên địa chỉ. Không tự thử lại."""
    url = f"{GRAPH_URL}/{endpoint}"
    headers = {"Authorization": f"Bearer {token}"}
    data = None
    params = params or {}
    if method == "GET":
        url += "?" + urllib.parse.urlencode(params)
    elif file:
        boundary = uuid.uuid4().hex
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
        chunks = []
        for key, value in params.items():
            chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
        kind = "image/png" if file.suffix.lower() == ".png" else "image/jpeg"
        chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="source"; filename="image{file.suffix.lower()}"\r\nContent-Type: {kind}\r\n\r\n'.encode())
        chunks += [file.read_bytes(), f"\r\n--{boundary}--\r\n".encode()]
        data = b"".join(chunks)
    else:
        data = urllib.parse.urlencode(params).encode()
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        try:
            detail = json.load(error).get("error", {})
        except ValueError:
            detail = {}
        raise PublishError(f"Facebook từ chối ({error.code}, mã {detail.get('code')}): {detail.get('message', 'không rõ')}") from None
    except (urllib.error.URLError, TimeoutError) as error:
        hint = " Xem lại Page trước khi chạy lại." if method == "POST" else ""
        raise PublishError(f"không nối được tới Facebook: {getattr(error, 'reason', error)}.{hint}") from None


def connect():
    """Lấy Page ID và Page token. Nhận cả token system user lẫn Page token."""
    page_id = os.environ.get("FB_PAGE_ID", "").strip()
    token = os.environ.get("FB_PAGE_ACCESS_TOKEN", "").strip()
    if not page_id.isdigit() or not token:
        raise PublishError("chưa có đủ Secret FB_PAGE_ID (dãy số) và FB_PAGE_ACCESS_TOKEN")
    page = graph("GET", page_id, token, {"fields": "name,access_token"})
    page_token = page.get("access_token", token)
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::add-mask::{page_token}")
    return page_id, page_token, page.get("name", "")


def normalize(text):
    return " ".join((text or "").split())


def find_existing(page_id, token, text):
    """Tìm bài cùng chữ trong 100 bài đã đăng và đang hẹn, để không đăng trùng."""
    for edge in ("published_posts", "scheduled_posts"):
        result = graph("GET", f"{page_id}/{edge}", token, {"fields": "message,permalink_url", "limit": 100})
        for item in result.get("data", []):
            if normalize(item.get("message")) == normalize(text):
                return item.get("permalink_url") or item.get("id")
    return None


def publish_post(post, page_id, token):
    text = final_text(post)
    existing = find_existing(page_id, token, text)
    if existing:
        summary(f"- {post['name']}: đã có trên Page, không đăng lại ({existing})")
        return
    params = {}
    if post["schedule"]:
        params["published"] = "false"
        params["scheduled_publish_time"] = int(parse_schedule(post["schedule"]).timestamp())
    if post["image"]:
        result = graph("POST", f"{page_id}/photos", token, dict(params, caption=text), post["image_path"])
    else:
        params["message"] = text
        if post["link"]:
            params["link"] = post["link"]
        result = graph("POST", f"{page_id}/feed", token, params)
    post_id = result.get("post_id") or result.get("id")
    state = f"đã hẹn giờ {post['schedule']}" if post["schedule"] else "đã đăng"
    summary(f"- {post['name']}: {state}, https://www.facebook.com/{post_id}")


def changed_posts(root, base, head, diff_filter):
    if not re.fullmatch(r"[0-9a-f]{40}", base) or not re.fullmatch(r"[0-9a-f]{40}", head) or set(base) == {"0"}:
        raise PublishError("không xác định được khoảng commit cần xét")
    output = subprocess.run(
        ["git", "-C", str(root), "diff", "--name-only", "--no-renames", f"--diff-filter={diff_filter}", base, head, "--", "posts"],
        check=True, capture_output=True, text=True).stdout
    return [line for line in output.splitlines() if line.endswith("/post.md")]


def removed_post(root, base, path):
    """Đọc post.md đã bị gỡ, từ commit gốc."""
    text = subprocess.run(["git", "-C", str(root), "show", f"{base}:{path}"],
                          check=True, capture_output=True, encoding="utf-8").stdout
    return parse_post(root, path, text.lstrip("\ufeff"))


def cancel_post(post, page_id, token):
    """Gỡ post.md khỏi kho là huỷ bài còn đang hẹn. Bài đã đăng thì không đụng tới."""
    text = normalize(final_text(post))
    result = graph("GET", f"{page_id}/scheduled_posts", token, {"fields": "message", "limit": 100})
    found = [item["id"] for item in result.get("data", []) if normalize(item.get("message")) == text]
    if not found:
        summary(f"- {post['name']}: không còn đang hẹn, trên Page không đụng tới gì")
        return
    for post_id in found:
        graph("DELETE", post_id, token)
    summary(f"- {post['name']}: đã huỷ bài hẹn giờ")


def run(args):
    root = Path(args.root)
    if args.command == "token":
        page_id, token, name = connect()
        graph("GET", f"{page_id}/published_posts", token, {"limit": 1})
        graph("GET", f"{page_id}/scheduled_posts", token, {"limit": 1})
        summary(f"Token đọc được Page: {name}. Chưa đăng gì. Quyền đăng chỉ biết chắc ở lần đăng đầu.")
        return

    paths, removed = args.posts, []
    if args.base:
        paths = changed_posts(root, args.base, args.head, "A" if args.command == "publish" else "AM")
        removed = [removed_post(root, args.base, path)
                   for path in changed_posts(root, args.base, args.head, "D")]
    if not paths and not removed:
        summary("Không có bài mới.")
        return

    posts, failed = [], []
    for path in paths:
        try:
            post = load_post(root, path)
            errors = check_post(post)
            if post["link"] and not errors and not args.offline:
                errors += [message for message in [check_link(post["link"])] if message]
        except (PublishError, UnicodeDecodeError) as error:
            failed.append(str(error))
            continue
        failed += [f"{post['path']}: {error}" for error in errors]
        posts.append(post)
    if failed:
        raise PublishError("\n".join(failed))

    if args.command == "check":
        summary("## Xem trước (chưa đăng gì)\n")
        for post in posts:
            summary(preview(post))
        for post in removed:
            summary(f"- Sẽ huỷ bài đang hẹn: {post['name']} ({post['schedule'] or 'không hẹn giờ'})")
        return

    page_id, token, _ = connect()
    summary("## Kết quả đăng")
    for post in posts:
        publish_post(post, page_id, token)
    # Đăng bài mới trước, huỷ sau: huỷ lỗi thì bài mới vẫn đã hẹn xong
    for post in removed:
        cancel_post(post, page_id, token)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["check", "publish", "token"])
    parser.add_argument("posts", nargs="*", help="đường dẫn post.md")
    parser.add_argument("--base", help="commit gốc; xét các bài đổi từ đó tới --head")
    parser.add_argument("--head")
    parser.add_argument("--root", default=".")
    parser.add_argument("--offline", action="store_true", help="không thử mở đường dẫn")
    args = parser.parse_args(argv)
    try:
        run(args)
    except PublishError as error:
        summary(f"Chưa xong:\n{error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
