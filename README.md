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
| `schedule` | Giờ hẹn phải là 19:30 giờ Việt Nam, ví dụ `2027-01-05T19:30+07:00` (từ 10 phút tới 75 ngày sau). Để trống là đăng ngay, chỉ dùng khi cần đăng gấp. Đổi giờ bài đã hẹn thì làm trong Meta Business Suite, sửa tệp không đổi được. |

## Thiết lập một lần

- Settings, Environments: `facebook`, Deployment branches chỉ `main`; Secrets `FB_PAGE_ID`, `FB_PAGE_ACCESS_TOKEN`.
- Bảo vệ nhánh `main`: chỉ vào qua PR.
- Actions, chạy tay `publish` với `check-token` để kiểm token trước bài đầu.

## Từ Pāli của ngày

`daily-word` lấy mục đã duyệt mang ngày hôm nay ở `dhammaware/website-source` (`data/sadda/`), ghép bài, vẽ ảnh thẻ và đăng lúc 08:30 giờ Việt Nam. Từ 12:00, khi từ hôm nay đã xong, máy hẹn sẵn từ của ngày mai trên Facebook; sửa mục từ sau đó thì phải sửa cả bài hẹn trong Meta Business Suite. Nếu chưa hẹn được từ hôm trước thì buổi sáng làm như sau: trang từ chưa lên thì chờ; lên sau 08:30 thì đăng ngay; tới 11:00 vẫn chưa lên thì lượt chạy báo lỗi. Sổ bài đã đăng ở nhánh `publish-log`.

- Xem trước, không đăng: Actions, chạy tay `daily-word` với `preview`; tải `daily-word-preview`.
- Bật: Settings, Secrets and variables, Actions, Variables: `DAILY_WORD_ENABLED` = `true`.
- Tắt: đổi biến ấy thành `false`. Bài đã hẹn giờ (hôm nay hoặc ngày mai) thì xoá ở Meta Business Suite.

## Khi lượt đăng lỗi

Xem Page trước. Nếu bài chưa có, chạy tay `publish` với đường dẫn bài. Máy so chữ với 100 bài gần nhất nên không đăng trùng.
