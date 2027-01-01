#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Kiểm thử publish.py với Facebook giả (không gọi mạng)."""

import io
import json
import os
import subprocess
import tempfile
import unittest
import urllib.error
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import publish

LINK = "https://tipitaka.dhammaware.org/"


class FakeFacebook:
    def __init__(self, existing=(), fail=False):
        self.calls, self.existing, self.fail = [], existing, fail

    def __call__(self, request, timeout=0):
        self.calls.append(request)
        url = request.full_url
        if self.fail and request.get_method() == "POST":
            body = io.BytesIO(json.dumps({"error": {"code": 190, "message": "token expired"}}).encode())
            raise urllib.error.HTTPError(url, 400, "bad", {}, body)
        if "fields=name" in url:
            result = {"name": "DhammaWare", "access_token": "page-token"}
        elif "_posts?" in url:
            result = {"data": [{"message": text, "permalink_url": "https://fb/x"} for text in self.existing]}
        else:
            result = {"id": "1_2"}
        return io.BytesIO(json.dumps(result).encode())

    def posted(self):
        return [call for call in self.calls if call.get_method() == "POST"]


class CancelTest(unittest.TestCase):
    POST = {"name": "x", "body": "Bài đang hẹn.", "image": "", "link": ""}

    def run_cancel(self, listed):
        calls = []

        def graph(method, endpoint, token, params=None, file=None):
            calls.append((method, endpoint))
            return {"data": [{"id": "1_9", "message": text} for text in listed]} if method == "GET" else {}

        with mock.patch("publish.graph", graph), redirect_stdout(io.StringIO()):
            publish.cancel_post(self.POST, "123", "t")
        return calls

    def test_deletes_only_the_matching_scheduled_post(self):
        self.assertEqual(self.run_cancel(["Bài khác.", "Bài đang hẹn."]),
                         [("GET", "123/scheduled_posts"), ("DELETE", "1_9")])

    def test_missing_scheduled_post_is_an_error(self):
        with self.assertRaises(publish.PublishError):
            self.run_cancel(["Bài khác."])


class PublishTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        env = {"FB_PAGE_ID": "123", "FB_PAGE_ACCESS_TOKEN": "secret-token"}
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.temp.cleanup)

    def write(self, body="Quý vị xem tại đây.", name="2027-01-05-search", link=LINK, image="", schedule=""):
        folder = self.root / "posts" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "post.md").write_text(
            f"---\nlink: {link}\nimage: {image}\nschedule: {schedule}\n---\n{body}\n", encoding="utf-8")
        if image:
            (folder / image).write_bytes(b"\x89PNG fake")
        return f"posts/{name}/post.md"

    def run_cli(self, *argv, facebook=None):
        facebook = facebook or FakeFacebook()
        out = io.StringIO()
        with mock.patch("urllib.request.urlopen", facebook), redirect_stdout(out):
            code = publish.main([*argv, "--root", str(self.root), "--offline"])
        return code, out.getvalue(), facebook

    def test_check_never_calls_facebook(self):
        code, out, facebook = self.run_cli("check", self.write())
        self.assertEqual((code, facebook.calls), (0, []))
        self.assertIn("chưa đăng gì", out)

    def test_check_rejects_bad_posts(self):
        for options in ({"body": "Xin mời!"}, {"body": "Trang này miễn phí."}, {"body": ""},
                        {"link": "https://example.com/"}, {"body": "Xem https://example.com/a"},
                        {"schedule": "2027-01-05T07:00"}, {"schedule": "2020-01-01T07:00+07:00"}):
            with self.subTest(options=options):
                code, _, facebook = self.run_cli("publish", self.write(**options))
                self.assertEqual((code, facebook.calls), (1, []))

    def test_bad_path(self):
        self.assertEqual(self.run_cli("check", "posts/../x/post.md")[0], 1)

    def test_link_post(self):
        code, out, facebook = self.run_cli("publish", self.write())
        self.assertEqual(code, 0)
        [call] = facebook.posted()
        self.assertTrue(call.full_url.endswith("/123/feed"))
        self.assertIn(b"link=https", call.data)
        self.assertEqual(call.get_header("Authorization"), "Bearer page-token")
        self.assertNotIn("token", out.replace("Token", ""))

    def test_photo_post_carries_link_in_caption(self):
        code, _, facebook = self.run_cli("publish", self.write(image="image.png"))
        self.assertEqual(code, 0)
        [call] = facebook.posted()
        self.assertTrue(call.full_url.endswith("/123/photos"))
        self.assertIn(LINK.encode(), call.data)
        self.assertIn(b"PNG fake", call.data)

    def test_scheduled_post(self):
        when = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(timespec="minutes")
        code, _, facebook = self.run_cli("publish", self.write(schedule=when))
        self.assertEqual(code, 0)
        self.assertIn(b"published=false", facebook.posted()[0].data)
        self.assertIn(b"scheduled_publish_time=", facebook.posted()[0].data)

    def test_no_duplicate(self):
        code, out, facebook = self.run_cli("publish", self.write(), facebook=FakeFacebook(existing=["Quý vị  xem tại đây."]))
        self.assertEqual((code, facebook.posted()), (0, []))
        self.assertIn("không đăng lại", out)

    def test_facebook_error_is_reported_once(self):
        code, out, facebook = self.run_cli("publish", self.write(), facebook=FakeFacebook(fail=True))
        self.assertEqual((code, len(facebook.posted())), (1, 1))
        self.assertIn("token expired", out)
        self.assertNotIn("secret-token", out)

    def test_token_check_posts_nothing(self):
        code, out, facebook = self.run_cli("token")
        self.assertEqual((code, facebook.posted()), (0, []))
        self.assertIn("DhammaWare", out)

    def test_only_added_posts_are_published(self):
        def git(*args):
            return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                                  check=True, capture_output=True, text=True).stdout.strip()
        git("init", "-q")
        self.write(name="2027-01-01-old")
        git("add", "-A"); git("commit", "-qm", "1")
        base = git("rev-parse", "HEAD")
        self.write(name="2027-01-01-old", body="Sửa chữ bài cũ.")
        self.write(name="2027-01-02-new", body="Bài mới.")
        git("add", "-A"); git("commit", "-qm", "2")
        head = git("rev-parse", "HEAD")
        self.assertEqual(publish.changed_posts(self.root, base, head, "A"), ["posts/2027-01-02-new/post.md"])
        code, _, facebook = self.run_cli("publish", "--base", base, "--head", head)
        self.assertEqual((code, len(facebook.posted())), (0, 1))


if __name__ == "__main__":
    unittest.main()
