#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Kiểm thử daily_word.py với Facebook giả (không gọi mạng)."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest import mock

import daily_word
from test_publish import FakeFacebook

ENTRY = {
    "id": "sanna", "lemma": "saññā", "status": "approved", "publish_date": "2026-12-31",
    "syllables": "sañ·ñā", "ipa": "/sa/", "pos": {"vi": "danh từ"},
    "meanings": [{"vi": "tưởng.", "en": "perception", "evidence": "under_review"}],
    "formation": {"vi": "DPD: saṃ + √ñā."}, "related": [{"pali": "paññā", "vi": "tuệ"}],
    "grammar": {"points": {"vi": ["Giống cái (DPD)."]}},
    "examples": [{"tier": "canon", "pali": "Sañjānāti.", "vi": "Nhận ra.", "en": "It perceives.",
                  "vi_src": "ai", "en_src": "sujato",
                  "ref_vi": "Majjhimanikāya, Mahāvedallasutta (MN 43) (SuttaCentral: MN 43), bản VRI/CST4"}],
}


def at(clock):
    return datetime.fromisoformat(f"2026-12-31T{clock}:00+07:00")


class DailyWordTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.write(ENTRY)
        env = {"FB_PAGE_ID": "123", "FB_PAGE_ACCESS_TOKEN": "secret-token",
               "GITHUB_OUTPUT": str(self.root / "output")}
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, entry):
        (self.root / "data").mkdir(exist_ok=True)
        (self.root / "data" / f"{entry['id']}.json").write_text(json.dumps(entry), encoding="utf-8")

    def run_command(self, command, clock="05:00", facebook=None, live=True):
        args = [command, "--data", str(self.root / "data"), "--log", str(self.root / "log.jsonl"),
                "--out", str(self.root / "out")]
        problem = "" if live else "không mở được (404)"
        with mock.patch("publish.check_link", return_value=problem), \
                mock.patch("urllib.request.urlopen", facebook or FakeFacebook()), \
                redirect_stdout(io.StringIO()) as printed:
            code = daily_word.main(args, now=at(clock))
        return code, printed.getvalue()

    def ready(self):
        return (self.root / "output").read_text().split()[-1] == "ready=true"

    def post(self, clock, facebook):
        self.run_command("plan", clock)
        (self.root / "out" / "card.png").write_bytes(b"\x89PNG fake")
        return self.run_command("publish", clock, facebook)

    def records(self):
        return daily_word.read_log(self.root / "log.jsonl")

    def test_post_text(self):
        text, card = daily_word.compose(ENTRY)
        self.assertTrue(text.startswith("saññā: tưởng.\nMời quý vị đọc chậm, cùng một câu kinh.\n"))
        self.assertIn("Câu kinh · MN 43, Mahāvedallasutta", text)
        self.assertIn("đang đối chiếu", text)
        self.assertIn("bản nháp của AI", text)
        self.assertIn("https://dhammaware.org/sadda/sanna/", text)
        self.assertNotIn("!", text)
        self.assertEqual(card["meaning"], "tưởng")

    def test_short_meaning_and_hook(self):
        meaning = "(phiền não) sự dập tắt hoàn toàn; sự giải thoát trọn vẹn; Niết-bàn."
        self.assertEqual(daily_word.short_meaning(meaning), ["sự dập tắt hoàn toàn", "Niết-bàn"])
        self.assertEqual(daily_word.short_meaning("con đường; lối đi."), ["con đường", "lối đi"])
        entry = dict(ENTRY, formation={"vi": "nī + √vā; nghĩa đen “thổi tắt đi”. Tiền tố nī."})
        self.assertEqual(daily_word.hook(entry, []), "Nghĩa đen là “thổi tắt đi”.")

    def test_early_run_schedules_at_half_past_eight(self):
        facebook = FakeFacebook()
        self.assertEqual(self.post("05:00", facebook)[0], 0)
        body = facebook.posted()[0].data
        self.assertIn(b"scheduled_publish_time", body)
        self.assertEqual(self.records()[0]["at"], "2026-12-31T08:30:00+07:00")

    def test_late_run_publishes_now(self):
        facebook = FakeFacebook()
        self.post("09:00", facebook)
        self.assertNotIn(b"scheduled_publish_time", facebook.posted()[0].data)
        self.assertEqual(self.records()[0]["state"], "published")
        # FakeFacebook trả "1_2": sổ công khai chỉ giữ phần sau, không giữ Page ID
        self.assertEqual(self.records()[0]["post_id"], "2")

    def test_log_stops_second_post(self):
        facebook = FakeFacebook()
        self.post("05:00", facebook)
        self.run_command("plan", "06:00")
        self.assertFalse(self.ready())
        self.run_command("publish", "06:00", facebook)
        self.assertEqual(len(facebook.posted()), 1)

    def test_page_already_has_word(self):
        facebook = FakeFacebook(existing=[daily_word.compose(ENTRY)[0]])
        self.post("05:00", facebook)
        self.assertEqual(facebook.posted(), [])
        self.assertEqual(self.records()[0]["state"], "found")

    def test_waits_for_page_then_fails_at_eleven(self):
        self.assertEqual(self.run_command("plan", "08:00", live=False)[0], 0)
        self.assertFalse(self.ready())
        self.assertEqual(self.run_command("plan", "11:07", live=False)[0], 1)

    def test_afternoon_run_schedules_tomorrow_after_today_is_done(self):
        self.write(dict(ENTRY, id="magga", lemma="magga", publish_date="2027-01-01"))
        facebook = FakeFacebook()
        self.post("05:00", facebook)
        self.assertEqual(self.post("17:00", facebook)[0], 0)
        self.assertEqual(self.records()[1]["id"], "magga")
        self.assertEqual(self.records()[1]["at"], "2027-01-01T08:30:00+07:00")
        self.assertIn(b"scheduled_publish_time", facebook.posted()[1].data)

    def test_afternoon_run_posts_missed_today_first(self):
        self.write(dict(ENTRY, id="magga", lemma="magga", publish_date="2027-01-01"))
        facebook = FakeFacebook()
        self.post("13:00", facebook)
        self.assertEqual(self.records()[0]["id"], "sanna")
        self.assertEqual(self.records()[0]["state"], "published")

    def test_no_entry_or_draft_posts_nothing(self):
        self.write(dict(ENTRY, status="draft"))
        code, printed = self.run_command("plan")
        self.assertEqual(code, 0)
        self.assertFalse(self.ready())
        self.assertIn("không có mục từ đã duyệt", printed)

    def test_bad_data_fails(self):
        for change in ({"meanings": []}, {"lemma": ""}, {"formation": {"vi": "Lạ!"}}):
            self.write(dict(ENTRY, **change))
            self.assertEqual(self.run_command("plan")[0], 1, change)

    def test_facebook_error_is_not_logged(self):
        self.assertEqual(self.post("05:00", FakeFacebook(fail=True))[0], 1)
        self.assertEqual(self.records(), [])


if __name__ == "__main__":
    unittest.main()
