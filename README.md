# Pickleball Analysis 1.1.1

Phần mềm nội bộ của CLB: phân tích video một trận pickleball **đánh đôi** quay bằng một camera đặt cố định, rồi
làm một trang báo cáo tiếng Việt cho trận — 3 điều cần sửa (bấm vào là xem đúng lúc trong video), điều đang làm tốt,
thẻ chỉ số của từng người chơi — cùng phim cả trận có lớp phủ và các clip dọc để chia sẻ. Chạy trên máy tính của CLB,
không gửi video đi đâu. Hướng dẫn từng màn hình: [`docs/USER_GUIDE_VI.md`](docs/USER_GUIDE_VI.md).

## 1. Cài đặt (một lần)

Cần: Windows 10 / 11 64-bit, ổ đĩa trống ít nhất 20 GB (`pba doctor` nhắc khi ít hơn), mạng Internet khi cài.
Card NVIDIA (ví dụ GTX 1650) giúp phân tích nhanh hơn nhiều; không có card thì phần mềm vẫn chạy, chỉ chậm hơn.

1. Tải mã nguồn: trên trang GitHub bấm **Code → Download ZIP** rồi giải nén (hoặc `git clone`).
2. Mở thư mục vừa giải nén, bấm vào thanh địa chỉ, gõ `powershell` rồi Enter. Trong cửa sổ hiện ra, chạy:

   ```powershell
   powershell -ExecutionPolicy Bypass -File install.ps1
   ```

3. Chờ: lần đầu tải khoảng 3 GB (chủ yếu là torch), nên mất từ vài phút tới nửa giờ tuỳ mạng. Trình cài tự làm: cài
   `uv` và Python 3.10, cài torch (bản CUDA khi máy có card NVIDIA), các gói đã ghim phiên bản (`requirements.lock`),
   tải và kiểm tra các mô hình nhận diện, cài `ffmpeg` nếu thiếu, tạo lối tắt **Pickleball Analysis** trên Desktop.
   Cuối cùng nó chạy `pba doctor` và in kết quả kiểm tra máy: "Kết quả: sẵn sàng." là đã cài xong; các dòng
   "Cảnh báo" (ví dụ không có GPU) không chặn việc dùng; các dòng "LỖI" (chữ đỏ ở cuối) phải sửa rồi chạy lại.

Phần mềm nằm ở `%LOCALAPPDATA%\PickleballAnalysis`; các trận đã phân tích nằm ở `Documents\Pickleball\tran`. Thư mục
đã giải nén ở bước 1 có thể xoá sau khi cài.

## 2. Quay sân

Đặt camera cố định **sau một đầu sân, chính giữa, cao 3,5–5 m**, nhìn thấy cả bốn góc sân và lưới; quay ngang 1080p
30 hoặc 60 khung/giây, khoá phơi sáng, tắt chống rung, không zoom, không di chuyển camera trong trận. Chi tiết và cách
kiểm tra: [`docs/CAMERA_SETUP.md`](docs/CAMERA_SETUP.md).

## 3. Phân tích một trận

1. Mở lối tắt **Pickleball Analysis** trên Desktop. Trình duyệt mở trang **Thư viện trận** (một cửa sổ nhỏ thu gọn
   dưới thanh tác vụ giữ ứng dụng chạy; đóng nó là tắt ứng dụng).
2. Bấm **Trận mới**:
   1. **Video trận đấu** — bấm **Chọn video…** (hoặc dán đường dẫn rồi bấm **Mở**).
   2. **Sân** — kéo thanh trượt tới một khung hình thấy rõ sân, bấm **Dùng khung này**, rồi bấm lên ảnh các điểm sân
      theo tên trong danh sách (ít nhất 6 điểm ở nhiều phía, có đỉnh cột lưới nếu thấy), bấm **Giải sân**. Phần mềm vẽ
      lại đường sân lên ảnh và ghi sai số; khi đường vẽ trùng vạch sân, bấm **Dùng sân này**.
   3. **Tên người chơi** — không bắt buộc. Đội A là đội ở đầu sân gần camera trong pha đầu tiên có đủ bốn người; số 1
      là người ở ô bên phải của chính đội mình khi nhìn về lưới — trên hình: A1 bên phải, A2 bên trái; B1 bên trái, B2
      bên phải.
   4. Bấm **Phân tích**.
3. Trang **Đang chạy** hiện từng bước, thời gian đã chạy và ước tính (theo lần chạy trước trên máy này). Có thể đóng
   trình duyệt: phân tích vẫn chạy, và máy không tự ngủ trong lúc chạy. Mở lại lối tắt để xem tiến độ.

## 4. Đọc trang báo cáo

Trong **Thư viện trận**, mỗi trận có các nút:

- **Mở báo cáo** — trang của trận. Trang bìa ghi video, hai đội và mục lục; rồi **Tóm tắt trận đấu** (độ tin cậy của
  lần phân tích, tỉ số ước tính, diễn biến từng pha); **3 điều cần sửa** (mỗi thẻ ghi người chơi; nút **Xem lỗi** mở
  đúng những lúc đó trong video, có lớp phủ: vòng và mã người chơi, đường bóng, điểm rơi) và **Điều đang làm tốt**; thẻ
  chỉ số của từng người; rồi các phần chi tiết. Mọi phần đều mở sẵn. In từ Chrome hoặc Edge (Ctrl+P, "Lưu dưới dạng
  PDF", bỏ chọn "Đầu trang và chân trang") ra các trang ngang 960 × 540 pt như bản mẫu, mỗi phần từ một trang mới (riêng
  «Điều đang làm tốt» cùng trang với «3 điều cần sửa»). Tên đặt ở bước
  "Tên người chơi" hiện thay cho mã A1 … B2.
- **Xem cả trận** — phim `xem_ca_tran.mp4`: các pha bóng nối liền, có lớp phủ và mục từng pha.
- **Clip chia sẻ: 1 … 5** — các clip dọc 9:16 của những pha có nhiều cú đánh nhất, mỗi số một clip.
- **Mở thư mục** — mở thư mục của trận trong File Explorer.
- **Tiếp tục** — khi lần chạy dừng: vì lỗi thì chạy tiếp từ chỗ dừng; vì chưa nhận ra sân thì mở lại bước bấm sân
  của chính trận đó (phần nhận diện đã xong được dùng lại).

## 5. Chia sẻ

Clip dọc nằm trong thư mục `share\` của trận (các số sau **Clip chia sẻ:** hoặc **Mở thư mục**): mỗi clip là một pha, khung dọc
1080 × 1920 đi theo pha bóng, có lớp phủ và nhãn "Pha N" ở góc dưới bên trái — gửi được qua Zalo, Messenger. Trang
báo cáo (`report.html`) mở được trên máy khác nếu gửi kèm cả thư mục của trận.

Trước khi chia sẻ video có người khác trong hình, hãy hỏi họ.

## 6. Cập nhật

Đóng cửa sổ Pickleball Analysis và chờ các trận đang phân tích chạy xong (trình cài từ chối khi còn gì đang chạy). Tải
bản mới (Download ZIP, giải nén) rồi chạy lại `install.ps1` như ở bước cài đặt. Trình cài thay chương trình (kể cả
`config\default.yaml` của nó), giữ nguyên các trận trong `Documents\Pickleball\tran`. Xem thay đổi trong
[`CHANGELOG.md`](CHANGELOG.md).

## 7. Gỡ cài đặt

Xoá thư mục `%LOCALAPPDATA%\PickleballAnalysis` và lối tắt **Pickleball Analysis** trên Desktop. Các trận đã phân tích
ở `Documents\Pickleball\tran` là của bạn: xoá hay giữ tuỳ ý. (`uv` và `ffmpeg` gỡ trong Settings → Apps nếu muốn.)

## Khi có lỗi

Mở PowerShell và chạy `& "$env:LOCALAPPDATA\PickleballAnalysis\.venv\Scripts\pba.exe" doctor`: phần mềm kiểm tra
Python, GPU (và nhiệt độ: ≥ 85 °C là máy cần làm mát), ffmpeg, các mô hình và ổ đĩa, rồi nói điều cần sửa. Nhật ký
của mỗi lần chạy nằm ở `run.log` trong thư mục của trận; nhật ký của ứng dụng (mở, đóng, mọi lỗi) ở
`Documents\Pickleball\tran\app.log`.

## Giấy phép

Mã nguồn: MIT (xem `LICENSE`), fork từ [sumanblack666/pickleball-analysis](https://github.com/sumanblack666/pickleball-analysis).
Thư viện `ultralytics` và các mô hình của nó (kể cả hai mô hình đi kèm trong `models/`) theo giấy phép **AGPL-3.0**:
phần mềm này chỉ dùng nội bộ trong CLB; phân phối ra ngoài là quyết định của chủ dự án.

## Dành cho người phát triển

```powershell
uv venv --python 3.10 .venv
uv pip install --python .venv\Scripts\python.exe torch==2.6.0+cu124 torchvision==0.21.0+cu124 --index-url https://download.pytorch.org/whl/cu124
uv pip install --python .venv\Scripts\python.exe -r requirements.lock -e .[dev]
.venv\Scripts\python.exe -m pytest -q tests/unit
.venv\Scripts\ruff.exe check . ; .venv\Scripts\ruff.exe format --check .
```

Các lệnh dòng lệnh (`pba run`, `pba app`, `pba doctor`, `pba report`, `pba clips`, `pba share`, `pba trends`,
`pba reanalyze`, `pba review`, `pba qc`): `pba <lệnh> --help` và [`docs/SPEC.md`](docs/SPEC.md) §8. Mọi ngưỡng ở
`config/default.yaml`. Đặc tả: [`docs/SPEC.md`](docs/SPEC.md) · nghiệm thu: [`docs/ACCEPTANCE.md`](docs/ACCEPTANCE.md).
