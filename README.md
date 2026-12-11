# Pickleball Analysis 2.0.0

Phần mềm nội bộ của CLB: phân tích video một trận pickleball **đánh đôi** (hoặc một clip ngắn **một pha bóng**) quay bằng một camera đặt cố định, tạo trạng thái trận đấu (`game_state.json`) và trang báo cáo tiếng Việt — 3 điều cần sửa (bấm vào là tua đúng lúc trên video gốc kèm lớp phủ trực tiếp), phát lại pha bóng 2D/3D, điều đang làm tốt, thẻ chỉ số từng người chơi, xem gọn trên điện thoại, bản in PDF và liên kết riêng tự xoá sau thời hạn tải. Chạy hoàn toàn trên máy tính của CLB, không gửi video đi đâu. Hướng dẫn từng màn hình: [`docs/USER_GUIDE_VI.md`](docs/USER_GUIDE_VI.md).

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

- **Mở báo cáo** — trang của trận (`report.html`, chạy offline không cần mạng và hiển thị gọn trên điện thoại 360–430 px). Trang bìa ghi video, hai đội và mục lục; **Tóm tắt trận đấu** (độ tin cậy, tỉ số ước tính, diễn biến từng pha); **Video lớp phủ trực tiếp** vẽ vòng người chơi, đường bóng, điểm nảy và sân thu nhỏ trực tiếp trên video gốc, có chú giải độ chắc chắn (quan sát / dự đoán / nội suy) và nút **Chỉ sự kiện tin cậy**; **3 điều cần sửa** (nút **Xem lỗi** tua ngay đúng khoảnh khắc lỗi trên video) và **Điều đang làm tốt**; **Phát lại 2D / 3D** từng pha trong Danh sách pha bóng (3 góc máy, tốc độ 0,5× / 1× / 2×); thẻ chỉ số từng người và các phần chi tiết. In từ Chrome/Edge (Ctrl+P, "Lưu dưới dạng PDF") ra khổ ngang 960 × 540 pt.
- **Liên kết riêng** — mỗi trận xong có một đường dẫn riêng bảo mật (`/s/<token>/`, hết hạn mặc định sau `app.link_hours: 72` giờ) chỉ mở đúng trận đó (báo cáo, PDF, gói ngoại tuyến). Bấm **Tôi đã tải xong** hoặc quá hạn sẽ tự động xoá toàn bộ thư mục trận.
- **Gói ngoại tuyến (`pba package`)** — trận hoàn tất nhanh mà không chờ kết xuất lại từng clip; khi cần phim `xem_ca_tran.mp4`, clip dọc `share/` 9:16 hoặc tệp `package.zip`, chạy `pba package <thư mục trận>`.
- **Hàng đợi nhiều trận (`app.workers`)** — có thể gửi thêm trận mới trong khi máy đang phân tích; các trận chờ chạy lần lượt theo thứ tự FIFO, tự phục hồi sau khi khởi động lại ứng dụng và khoá GPU để không tranh chấp.
- **Clip một pha bóng (`--mode auto` / `rally`)** — đưa clip ngắn một pha bóng để nhận báo cáo riêng cho pha đó (bảng từng cú đánh, lớp phủ, kỹ thuật, phát lại 2D/3D) mà không cần tỉ số trận hay bộ 3 điều cần sửa thiếu mẫu.
- **Mở thư mục** — mở thư mục của trận trong File Explorer.
- **Tiếp tục** — khi lần chạy dừng: vì lỗi thì chạy tiếp từ chỗ dừng; vì chưa nhận ra sân thì mở lại bước bấm sân của chính trận đó (phần nhận diện đã xong được dùng lại).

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
Danh sách đầy đủ mọi mô hình, thư viện bên thứ ba và phông chữ đi kèm xem tại [`THIRD_PARTY.md`](THIRD_PARTY.md) và `models/registry.json` (`pba doctor` in rõ giấy phép từng mô hình và đề xuất `detect.profile`). Thư viện `ultralytics` và 4 trọng số YOLO theo giấy phép **AGPL-3.0** (cần giấy phép thương mại nếu phân phối mã đóng).

## Dành cho người phát triển

```powershell
uv venv --python 3.10 .venv
uv pip install --python .venv\Scripts\python.exe torch==2.6.0+cu124 torchvision==0.21.0+cu124 --index-url https://download.pytorch.org/whl/cu124
uv pip install --python .venv\Scripts\python.exe -r requirements.lock -e .[dev]
.venv\Scripts\python.exe -m pytest -q tests/unit
.venv\Scripts\ruff.exe check . ; .venv\Scripts\ruff.exe format --check .
```

Các lệnh dòng lệnh (`pba job`, `pba run`, `pba state`, `pba package`, `pba app`, `pba doctor`, `pba eval`, `pba bench`, `pba ingest`, `pba report`, `pba clips`, `pba share`, `pba trends`, `pba reanalyze`, `pba review`, `pba qc`): `pba <lệnh> --help` và [`docs/SPEC.md`](docs/SPEC.md) §8. Mọi ngưỡng ở `config/default.yaml`. Đặc tả: [`docs/SPEC.md`](docs/SPEC.md) · nghiệm thu: [`docs/ACCEPTANCE.md`](docs/ACCEPTANCE.md).
