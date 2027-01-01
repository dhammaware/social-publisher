# social-publisher

Đăng bài giới thiệu dhammaware.org và tipitaka.dhammaware.org lên Facebook Page bằng Graph API chính thức.

## Một bài đăng

1. Chép `templates/post.md` thành `posts/YYYY-MM-DD-ten-bai/post.md` (ảnh, nếu có, để cùng thư mục).
2. Mở PR. Lượt `check` kiểm bài và hiện bản xem trước; chưa đăng gì.
3. Gộp PR là lệnh đăng. Đường dẫn bài hiện ở trang của lượt `publish`.

Kho công khai, nên chỉ đưa vào bài đã duyệt chữ.

## Khai báo trong post.md

| Khoá | Ý nghĩa |
| --- | --- |
| `link` | Đường dẫn thuộc một trong hai trang. Để trống nếu không có. |
| `image` | Tên tệp `.jpg` hoặc `.png` cùng thư mục, tối đa 10 MB. |
| `schedule` | Để trống là đăng ngay; hoặc `2027-01-05T07:00+07:00` (từ 10 phút tới 75 ngày sau). |

## Thiết lập một lần

- Settings, Environments: `facebook`, Deployment branches chỉ `main`; Secrets `FB_PAGE_ID`, `FB_PAGE_ACCESS_TOKEN`.
- Bảo vệ nhánh `main`: chỉ vào qua PR.
- Actions, chạy tay `publish` với `check-token` để kiểm token trước bài đầu.

## Huỷ bài đang hẹn

Xoá `post.md` của bài trong một PR rồi gộp. Máy huỷ bài còn đang hẹn trên Page; bài đã đăng thì không đụng tới.

## Từ Pāli của ngày

`daily-word` lấy mục đã duyệt mang ngày hôm nay ở `dhammaware/website-source` (`data/sadda/`), ghép bài, vẽ ảnh thẻ và đăng lúc 08:30 giờ Việt Nam. Trang từ chưa lên thì chờ; lên sau 08:30 thì đăng ngay; tới 11:00 vẫn chưa lên thì lượt chạy báo lỗi. Sổ bài đã đăng ở nhánh `publish-log`.

- Xem trước, không đăng: Actions, chạy tay `daily-word` với `preview`; tải `daily-word-preview`.
- Bật: Settings, Secrets and variables, Actions, Variables: `DAILY_WORD_ENABLED` = `true`.
- Tắt: đổi biến ấy thành `false`. Bài đã hẹn giờ trong ngày thì xoá ở Meta Business Suite.

## Khi lượt đăng lỗi

Xem Page trước. Nếu bài chưa có, chạy tay `publish` với đường dẫn bài. Máy so chữ với 100 bài gần nhất nên không đăng trùng.
