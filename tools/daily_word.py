#!/usr/bin/env python3
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Ghép và đăng bài "Từ Pāli của ngày" từ mục từ đã duyệt của DhammaSadda."""

import argparse
import json
import os
import re
import sys
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

import publish
from publish import PublishError

VIETNAM = timezone(timedelta(hours=7))
POST_AT = time(8, 30)
# Từ giờ này, xong từ hôm nay thì hẹn sẵn từ ngày mai (lịch GitHub hay bỏ lượt buổi sáng)
NEXT_DAY_FROM = time(12, 0)
# Từ giờ này mà trang từ vẫn chưa lên thì báo lỗi
GIVE_UP_AT = time(11, 0)
PAGE_URL = "https://dhammaware.org/sadda/{}/"
# Dòng đầu mở bằng chính từ ấy; find_posted cũng nhận bài theo phần đầu này
HEADER = "{}: "
# Nghĩa ngắn trên ảnh và dòng đầu: hai nét đầu chỉ gộp khi đủ ngắn
SHORT_MEANING_LIMIT = 40
ENTRY_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def entry_date(entry):
    return entry.get("publish_date") or entry.get("approved_date")


def find_entry(data_dir, date):
    """Mục đã duyệt mang đúng ngày; không có thì None. Không lấy mục cũ đăng bù."""
    files = sorted(Path(data_dir).glob("*.json"))
    if not files:
        raise PublishError(f"{data_dir}: không thấy dữ liệu mục từ")
    found = []
    for path in files:
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError) as error:
            raise PublishError(f"{path.name}: tệp mục từ hỏng ({error})") from None
        if entry.get("status") == "approved" and entry_date(entry) == date.isoformat():
            found.append(entry)
    if len(found) > 1:
        raise PublishError(f"{date}: có {len(found)} mục cùng ngày")
    return found[0] if found else None


def trim(text):
    return text.strip().rstrip(".")


def passage(entry):
    """Câu chánh tạng đầu tiên; không có thì câu đầu tiên (chú giải)."""
    examples = entry["examples"]
    return next((item for item in examples if item["tier"] == "canon"), examples[0])


def citation(example):
    """'… , Mahāvedallasutta (MN 43) (SuttaCentral: MN 43), …' thành 'MN 43, Mahāvedallasutta'."""
    head = example["ref_vi"].split(" (SuttaCentral")[0].split(", bản ")[0]
    last = head.split(", ")[-1]
    match = re.fullmatch(r"(.+?) \(([^()]+)\)", last)
    return f"{match.group(2)}, {match.group(1)}" if match else last


def short_meaning(text):
    """Nghĩa cốt lõi: bỏ chú thích ngoặc ở đầu, giữ nét đầu (thêm nét hai nếu ngắn) và thuật ngữ Hán Việt ở cuối."""
    parts = [part.strip() for part in trim(re.sub(r"^\([^)]*\)\s*", "", text)).split(";") if part.strip()]
    chosen = parts[:1]
    if len(parts) > 1 and len(parts[0]) + len(parts[1]) <= SHORT_MEANING_LIMIT:
        chosen = parts[:2]
    last = parts[-1]
    # Một chữ có gạch nối, viết hoa, như "Niết-bàn"
    if last not in chosen and last[0].isupper() and " " not in last:
        chosen.append(last)
    return chosen


def hook(entry, meaning):
    """Dòng thứ hai: nghĩa đen nếu mục từ có ghi; không thì lời mời đọc câu kinh."""
    literal = re.search(r"nghĩa đen (?:là )?“([^”]+)”", entry["formation"]["vi"])
    if literal:
        return f"Nghĩa đen là “{literal.group(1)}”."
    kind = "câu kinh" if passage(entry)["tier"] == "canon" else "câu chú giải"
    return f"Mời quý vị đọc chậm, cùng một {kind}."


def compose(entry):
    """Trả về (chữ bài đăng, dữ liệu ảnh thẻ). Thiếu trường nào cần thiết thì dừng."""
    try:
        if not ENTRY_ID.fullmatch(entry["id"]):
            raise ValueError("mã mục không hợp lệ")
        meanings = entry["meanings"]
        example = passage(entry)
        vietnamese_source = {"ai": "bản nháp của AI, chờ người biên tập", "mc": "Hòa thượng Thích Minh Châu"}
        english_source = {"sujato": "Bhikkhu Sujato, CC0", "ai": "AI draft"}
        required = [entry["lemma"], entry["syllables"], entry["ipa"], entry["pos"]["vi"], meanings[0]["vi"],
                    meanings[0]["en"], entry["formation"]["vi"], example["pali"], example["vi"], example["en"]]
        if not all(isinstance(value, str) and value.strip() for value in required):
            raise ValueError("có trường để trống")
        under_review = any(item["evidence"] != "verified" for item in meanings)
        short = short_meaning(meanings[0]["vi"])
        formation = re.sub(r"^DPD:\s*", "", entry["formation"]["vi"]).split("; ")[0]
        # Mỗi đoạn vài dòng ngắn để đọc thoáng trên điện thoại; phần đầy đủ nằm ở trang từ
        lines = [HEADER.format(entry["lemma"]) + ", ".join(short) + ".", hook(entry, short), "",
                 f"{'Câu kinh' if example['tier'] == 'canon' else 'Câu chú giải'} · {citation(example)}",
                 example["vi"], "",
                 example["pali"], f"English: {example['en']}", "",
                 f"{entry['syllables']} {entry['ipa']} · {entry['pos']['vi']}",
                 f"Cấu tạo: {trim(formation)}.", "",
                 "Mời quý vị đọc đủ các nghĩa và bảng biến cách:", PAGE_URL.format(entry["id"]), "",
                 f"Nghĩa, cấu tạo: Digital Pāli Dictionary (CC BY-NC-SA 4.0){'; đang đối chiếu' if under_review else ''}.",
                 f"Pāli: bản Chaṭṭha Saṅgāyana của VRI. Bản Việt: {vietnamese_source[example['vi_src']]}. "
                 f"English: {english_source[example['en_src']]}.",
                 "© 2026 Devamanussānaṃ"]
        card = {"lemma": entry["lemma"], "meaning": "\n".join(short), "theme": "dark"}
    except (KeyError, IndexError, TypeError, AttributeError, ValueError) as error:
        raise PublishError(f"{entry.get('id', '?')}: mục từ thiếu hoặc sai trường ({error})") from None
    text = "\n".join(lines)
    errors = publish.check_post({"body": text, "link": "", "image": "", "schedule": ""})
    if errors:
        raise PublishError(f"{entry['id']}: " + "; ".join(errors))
    return text, card


def read_log(path):
    path = Path(path)
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def logged(records, date, entry_id):
    return any(item["date"] == date.isoformat() or item["id"] == entry_id for item in records)


def short_id(post_id):
    """Bỏ phần Page ID đứng trước dấu gạch dưới: sổ nằm ở kho công khai."""
    return str(post_id).rstrip("/").split("/")[-1].split("_")[-1]


def write_output(name, value):
    target = os.environ.get("GITHUB_OUTPUT")
    if target:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(f"{name}={value}\n")


def target_date(args, now):
    """Ngày của từ mà lượt này lo: hôm nay; sau NEXT_DAY_FROM mà hôm nay đã xong thì ngày mai."""
    today = now.date()
    if now.time() < NEXT_DAY_FROM:
        return today
    entry = find_entry(args.data, today)
    if entry and not logged(read_log(args.log), today, entry["id"]):
        return today
    return today + timedelta(days=1)


def prepare(args, now, date=None):
    """Ghép bài của ngày ra thư mục out; trả về (mục, ngày) hoặc (None, ngày)."""
    if args.date:
        date = datetime.strptime(args.date, "%Y-%m-%d").date()
    date = date or now.date()
    entry = find_entry(args.data, date)
    if not entry:
        publish.summary(f"Ngày {date} không có mục từ đã duyệt. Không đăng gì.")
        return None, date
    text, card = compose(entry)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "post.txt").write_text(text + "\n", encoding="utf-8")
    (out / "card.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
    (out / "entry.json").write_text(json.dumps({"date": date.isoformat(), "id": entry["id"],
                                                "lemma": entry["lemma"]}, ensure_ascii=False), encoding="utf-8")
    publish.summary(f"## Từ của ngày {date}: {entry['lemma']}\n\n```text\n{text}\n```")
    return entry, date


def plan(args, now):
    """Quyết định lượt này có đăng không."""
    write_output("ready", "false")
    if args.date:
        raise PublishError("--date chỉ dùng khi xem trước")
    entry, date = prepare(args, now, target_date(args, now))
    if not entry:
        return
    if logged(read_log(args.log), date, entry["id"]):
        publish.summary("Sổ đã ghi bài này. Không đăng lại.")
        return
    # Trang của từ ngày mai chỉ được dựng sau nửa đêm, nên chỉ thử đường dẫn của hôm nay
    problem = publish.check_link(PAGE_URL.format(entry["id"])) if date == now.date() else ""
    if problem:
        if now.time() >= GIVE_UP_AT:
            raise PublishError(f"trang từ vẫn chưa lên: {problem}")
        publish.summary(f"Trang từ chưa lên, chờ lượt sau: {problem}")
        return
    write_output("ready", "true")


def find_posted(page_id, token, header, url):
    """Bài của từ này trên Page (đã đăng hoặc đang hẹn), nhận theo dòng đầu và đường dẫn."""
    for edge in ("published_posts", "scheduled_posts"):
        result = publish.graph("GET", f"{page_id}/{edge}", token, {"fields": "message,permalink_url", "limit": 100})
        for item in result.get("data", []):
            message = item.get("message") or ""
            if message.startswith(header) and url in message.split():
                return item.get("id") or item.get("permalink_url")
    return None


def send(args, now):
    out = Path(args.out)
    meta = json.loads((out / "entry.json").read_text(encoding="utf-8"))
    text = (out / "post.txt").read_text(encoding="utf-8").strip()
    image = out / "card.png"
    if not image.is_file():
        raise PublishError("chưa vẽ được ảnh thẻ")
    date = datetime.strptime(meta["date"], "%Y-%m-%d").date()
    tomorrow_open = now.time() >= NEXT_DAY_FROM and date == now.date() + timedelta(days=1)
    if date != now.date() and not tomorrow_open:
        raise PublishError("chỉ đăng từ của hôm nay, hoặc hẹn từ ngày mai sau buổi trưa")
    if logged(read_log(args.log), date, meta["id"]):
        publish.summary("Sổ đã ghi bài này. Không đăng lại.")
        return
    page_id, token, _ = publish.connect()
    record = {"date": meta["date"], "id": meta["id"]}
    existing = find_posted(page_id, token, HEADER.format(meta["lemma"]), PAGE_URL.format(meta["id"]))
    if existing:
        record.update(post_id=existing, state="found")
    else:
        params = {"caption": text}
        when = datetime.combine(date, POST_AT, VIETNAM)
        # Facebook đòi giờ hẹn cách ít nhất 10 phút; chừa thêm 1 phút cho đường truyền
        if when - now >= publish.MIN_SCHEDULE + timedelta(minutes=1):
            params.update(published="false", scheduled_publish_time=int(when.timestamp()))
            record.update(state="scheduled", at=when.isoformat())
        else:
            record.update(state="published", at=now.isoformat(timespec="seconds"))
        result = publish.graph("POST", f"{page_id}/photos", token, params, image)
        record["post_id"] = result.get("post_id") or result.get("id")
    link = f"https://www.facebook.com/{record['post_id']}"
    record["post_id"] = short_id(record["post_id"])
    log = Path(args.log)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    publish.summary(f"- {meta['lemma']}: {record['state']} {record.get('at', '')}, {link}")


def main(argv=None, now=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["preview", "plan", "publish"])
    parser.add_argument("--data", default="site/data/sadda")
    parser.add_argument("--log", default="log/published.jsonl")
    parser.add_argument("--out", default="out")
    parser.add_argument("--date", help="YYYY-MM-DD, chỉ dùng khi xem trước")
    args = parser.parse_args(argv)
    now = (now or datetime.now(timezone.utc)).astimezone(VIETNAM)
    try:
        if args.command == "preview":
            prepare(args, now)
        elif args.command == "plan":
            plan(args, now)
        else:
            send(args, now)
    except PublishError as error:
        publish.summary(f"Chưa xong:\n{error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
