# Pickleball Performance Analytics

Công cụ nội bộ phân tích video pickleball **đánh đôi** quay bằng camera cố định của CLB: bảng vị trí người chơi,
bóng, pha bóng, chỉ số (KPI) và báo cáo tiếng Việt. Fork từ [sumanblack666/pickleball-analysis](https://github.com/sumanblack666/pickleball-analysis)
(mã nguồn MIT; hai model Ultralytics đi kèm theo AGPL — chỉ dùng nội bộ).

![Preview](outputs/preview.jpg)

## Bắt đầu nhanh (Windows, Python 3.10, dùng `uv`)

```powershell
# 1. Cài uv (một lần):  https://docs.astral.sh/uv/
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# 2. Lấy mã nguồn và tạo môi trường ảo
git clone https://github.com/vansyson1308/pickleball-analysis.git
cd pickleball-analysis
uv venv --python 3.10 .venv
.venv\Scripts\activate

# 3. Card NVIDIA (GTX 1650...): cài torch bản CUDA trước, rồi cài gói
uv pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
uv pip install -e .[dev]

# 4. Phân tích một video (60 giây đầu), kết quả vào runs\bcast
pba analyze data\test.mp4 --out runs\bcast --start 0 --end 60 --device auto

# 5. Kiểm tra nhanh kết quả và mở báo cáo
pba qc runs\bcast
start runs\bcast\report.html
```

Linux/macOS: giống hệt, thay `.venv\Scripts\activate` bằng `source .venv/bin/activate` và bỏ bước torch CUDA nếu chỉ chạy CPU.

Lần chạy đầu tiên tự tải model nhận diện người COCO `yolo26s.pt` vào `models/pretrained/` (được kiểm tra SHA-256 và
quét an toàn trước khi nạp). Không có mạng: đặt `persons: {source: object_model}` trong file cấu hình riêng.

## Lệnh

| Lệnh | Việc làm |
|---|---|
| `pba run VIDEO --out DIR [--config cfg.yaml] [--roster roster.json] [--points points.json \| --calib calib.json] [--device auto]` | **Một lệnh cho cả trận:** phân tích → tư thế → kỹ thuật → video từng pha → phim `xem_ca_tran.mp4` (các pha có lớp phủ nối liền, có mục từng pha) → `report.html` → kiểm tra. Thời gian từng bước ghi trong `DIR/run_summary.json`. Nếu chưa khóa được sân, lệnh dừng (mã 3) và nói bước tiếp: `pba review DIR`, mục "0. Sân", lưu `points.json`, chạy lại với `--points`; lần chạy lại dùng lại phần đã xong (không nhận diện lại) |
| `pba analyze VIDEO --out DIR [--config cfg.yaml] [--device auto\|cpu\|0] [--singles] [--start S --end S] [--stride N]` | Phân tích video → bảng Parquet/CSV + `metrics.json` + `report.html` |
| `pba report DIR [--config cfg.yaml] [--history DIR ...]` | Dựng lại `report.html` từ bảng trong DIR: màn hình đầu là độ tin cậy, 3 điều cần sửa (nút mở video đúng lúc) và điều đang làm tốt, rồi thẻ cầu thủ; các phần chi tiết mở khi bấm, in ra A4 thì mở hết; tên trong `roster.json` hiện trên trang. Với `--history` (các trận trước), cầu thủ có tên được so với trung bình của chính mình ở ≥ 3 trận trước |
| `pba clips DIR` | Cắt video từng pha bóng (`clips/<pha>.mp4`, bản có lớp phủ `_ov.mp4`, `clips/index.json`) để báo cáo mở đúng lúc |
| `pba trends DIR DIR ... --out DIR [--config cfg.yaml]` | So sánh các trận: `trends.csv` + `trends.html` theo tên cầu thủ (`roster.json`) |
| `pba reanalyze DIR` | Phân tích lại từ `detections.jsonl.gz` (không chạy model) |
| `pba review DIR` | Trang xem lại: đặt tên cầu thủ, sửa nhận diện |
| `pba qc DIR` | Kiểm tra hợp lệ (tốc độ, số người mỗi bên, schema) → `DIR/qc.json` |
| `pba label VIDEO` | Công cụ gán nhãn bằng bàn phím (dành cho kiểm thử) |
| `pba gui` | Giao diện desktop cũ (cần `pip install -e .[gui]`) |

Mọi ngưỡng nằm trong `config/default.yaml`; file `--config` chỉ cần ghi những khoá muốn đổi.

## Đầu ra (`DIR/`)

`players`, `ball`, `events`, `shots`, `rallies`, `pose`, `technique` (mỗi bảng có `.parquet` và `.csv`),
`metrics.json`, `report.html`, `run.json` (thời gian chạy, fps xử lý), `detections.jsonl.gz` (kết quả nhận diện thô). Định nghĩa cột: `docs/SPEC.md` §4.2.
Với `pba run` thêm: `keyframes/`, `clips/`, `xem_ca_tran.mp4` + `xem_ca_tran.json` (mục từng pha trong phim), `run_summary.json`.

## Tài liệu

- Đặc tả kỹ thuật: [`docs/SPEC.md`](docs/SPEC.md) · Tiêu chí nghiệm thu: [`docs/ACCEPTANCE.md`](docs/ACCEPTANCE.md)
- Tiến độ: [`docs/STATUS.md`](docs/STATUS.md) · Lắp camera ở sân: [`docs/CAMERA_SETUP.md`](docs/CAMERA_SETUP.md)
- Luật & huấn luyện: [`docs/domain/RULES_DIGEST.md`](docs/domain/RULES_DIGEST.md), [`docs/domain/COACHING_DIGEST.md`](docs/domain/COACHING_DIGEST.md)

## Phát triển

```bash
pip install -e .[dev]
pytest -q
ruff check . && ruff format --check .
```

Giấy phép: MIT (mã nguồn), xem `LICENSE`. Model Ultralytics: AGPL-3.0.
