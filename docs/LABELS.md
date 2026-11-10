# Gán nhãn video cho QC

`pba label` là công cụ gán nhãn cục bộ. Chủ sân / QC kiểm tra hình và tạo nhãn; đề xuất tự động không phải ground truth đã duyệt.
Không đưa video hoặc nhãn sân vào Git. Mọi lần lưu đều là bản nháp (`review_status: draft`, `reviewed_by: null`). QC ký duyệt riêng
sau khi kiểm tra. Công cụ không tự ký tên người duyệt.

```powershell
pba label VIDEO --out labels.json --mode identity --run runs/MATCH --labeller NAME
pba label VIDEO --out labels.json --mode rally --run runs/MATCH
pba label VIDEO --out labels.json --mode hit
pba label VIDEO --out labels.json --mode bounce
pba label VIDEO --out labels.json --mode ball --run runs/MATCH
```

Mở lại cùng `--out` để tiếp tục; công cụ kiểm tra đường dẫn video, fps, kích thước và số khung hình. `--run` cung cấp đề xuất từ
players/rallies/events/ball và giới hạn lấy mẫu danh tính trong các pha bóng. Không có `--run`: lấy mẫu toàn video, không có đề xuất.
Khoảng lấy mẫu mặc định 5 giây (`label.interval_s`); đổi bằng `--interval`. `label.step_s` mặc định 1 giây.

| Phím / thao tác | Tác dụng |
|---|---|
| `[` / `]` | Lùi / tiến một khung hình gốc |
| `,` / `.` | Danh tính: mẫu trước / sau trong các pha; chế độ khác: lùi / tiến một giây |
| `Space` | Phát / dừng |
| `1 2 3 4` | Chọn A1, A2, B1, B2 |
| `5 6` | Chọn người thay vào A3, B3 |
| `Shift+I/R/H/B/C` | Đổi sang identity / rally / hit / bounce / ball |
| Click ảnh | Identity: điểm chân người đang chọn; ball: tâm bóng |
| `Enter` | Identity/ball/rally: nhận đề xuất đang hiển thị; hit/bounce: đánh dấu khung hiện tại (hit kèm người đã chọn) |
| `S`, `a`/`b`, `E` | Rally: bắt đầu; chọn đội thắng A/B; kết thúc. Phím 1–6 chọn người giao bóng |
| `U` | Hoàn tác thao tác nhãn gần nhất |
| `W` | Lưu nháp |
| `Q` | Lưu nháp rồi đóng |
| `Esc` / đóng cửa sổ | Đóng, bỏ các thay đổi chưa lưu |

Điểm xám là đề xuất; điểm sáng là nhãn đã ghi. Hình có thể thu nhỏ để vừa màn hình nhưng tọa độ được lưu ở độ phân giải gốc.
Click lại cùng người trong cùng khung thay điểm cũ. Khung hình bắt đầu từ 0 trong **video gốc**; thời gian = frame / fps,
không tính từ đầu pha hay đầu đoạn phân tích. Mốc đầu/cuối pha là hai khung đã được người gán nhãn kiểm tra, bao gồm cả hai đầu.
`hit` là khung tiếp xúc vợt–bóng; `bounce` là khung bóng chạm mặt sân. Không gán nhãn tiếp xúc khi không nhìn thấy; chuyển sang khung rõ hơn
hoặc để thiếu. Trong chế độ identity, đánh dấu tất cả người chơi nhìn thấy ở mỗi mẫu; không suy đoán vị trí người bị che hoàn toàn.

## `labels.json`, phiên bản 1.0

```json
{
  "schema_version": "1.0",
  "video": "C:/footage/match.mp4",
  "fps": 30.0,
  "image_size": [1920, 1080],
  "n_frames": 36000,
  "review_status": "draft",
  "reviewed_by": null,
  "labeller": "human annotator name",
  "date": "2026-11-09",
  "tool_version": "0.1.0",
  "identity": [{"frame": 300, "player_id": "A1", "u": 512.2, "v": 800.1, "origin": "click"}],
  "rallies": [{"start_frame": 300, "end_frame": 600, "server_id": "A1", "winner_team": "B", "origin": "keyboard"}],
  "hits": [{"frame": 302, "player_id": "A1", "origin": "keyboard"}],
  "bounces": [{"frame": 320, "origin": "keyboard"}],
  "ball": [{"frame": 315, "u": 925.0, "v": 470.5, "origin": "click"}]
}
```

Tọa độ `u,v` tính bằng pixel, gốc trái-trên. `identity` lưu **điểm chân**, `ball` lưu **tâm bóng**. Các tập đều tồn tại, rỗng nếu chưa gán.
`origin` là `click`, `keyboard` hoặc `proposal`; nó chỉ ghi cách nhập. `server_id`/`winner_team` có thể null khi chưa rõ. Một người–khung
chỉ có một nhãn identity; hit, bounce, ball dùng một nhãn mỗi khung; rally cập nhật theo khung bắt đầu. Lưu theo thứ tự khung rồi mã người;
lưu lại không đổi nội dung cho byte giống nhau. Ghi qua tệp tạm rồi đổi tên để không để lại tệp JSON dở khi lưu.

## Duyệt danh tính của sản phẩm

`--labeller` ghi tên người gán nhãn; `date` ghi ngày tạo và `tool_version` ghi phiên bản đã cài. Nếu không nhập tên,
labeller là null: QC phải bổ sung nguồn gốc trước khi dùng làm ground truth. Mở lại tệp không tự ký duyệt bản nháp.

```powershell
pba analyze VIDEO --out runs/MATCH --roster roster.json
pba review runs/MATCH
pba reanalyze runs/MATCH --roster roster.json --corrections corrections.json
```

Trang `review/index.html` mở trực tiếp từ đĩa, có ảnh và dữ liệu đóng gói cục bộ. Xác nhận danh sách tải `roster.json`; chỉnh sửa theo pha
tải `corrections.json` dạng `{"schema_version":"1.0","ops":[...]}`. CLI cũng nhận trực tiếp mảng ops. Tất cả tag được giải cùng nhau
trước; các hàng trước tag sớm nhất giữ nguyên. Sau đó swap/unknown chạy theo thứ tự ghi trong `[t0,t1)`, cuối cùng là rally/score.
Tag không xóa swap/unknown đã ghi trước nó. Tag không khớp phát hiện hoặc không đổi hàng nào có cảnh báo trong CLI và metrics.
CLI in số hàng thêm/xóa/đổi mã/cập nhật cho từng thao tác. Với tag, số đếm là thay đổi quan sát được của người đó trong kết quả
chung của mọi tag, từ khung tag đến tag tiếp theo cùng mã (không phải chạy thử riêng từng tag); cùng một đổi mã có thể xuất hiện
ở số đếm của hai người. `updated` đếm thay đổi vị trí/tốc độ hoặc thuộc tính khác khi mã giữ nguyên.
Dùng swap cho hai mã bị đổi chỗ; dùng mã mới cho người thay vào. Các mốc/đội thắng hoặc điểm được nhập tay là chỉnh sửa
metadata, không phải suy luận luật tự động. Sau reanalyze, các lần chạy không cờ giữ nguyên roster/corrections đã dùng; đưa ops rỗng để xóa
các chỉnh sửa. Chỉ dùng tệp tải xuống sau khi đã kiểm tra chúng; không cần chạy lại detector.


## Hiệu chỉnh sân trong trang duyệt (M2c)

`pba review DIR` có bước **0. Sân**. Trạng thái `failed` dừng phân tích danh tính và các bảng phụ thuộc sân; CLI trả mã 3 nhưng vẫn lưu phát hiện. `unlocked` giữ các bảng và gắn cờ cần kiểm tra. `locked` là khóa tự động; `manual` dùng camera đã hiệu chỉnh bằng điểm. Bước Sân mở trước khi `failed` hoặc `unlocked`.

Chọn một khung rõ vạch sân. Các ảnh trong bước Sân giữ độ phân giải nguồn; có thể mở video gốc trên máy và chọn khung bất kỳ, không tải lên mạng. Chọn vùng trên ảnh rồi bấm điểm trong kính lúp 4–12×; phím mũi tên dịch tâm 1 pixel nguồn, Enter đặt điểm. Sơ đồ và danh sách chỉ điểm tiếp theo. Bỏ qua góc nằm ngoài ảnh bằng một lần bấm; cần ít nhất 6 điểm phân bố trên sân, nên dùng 8 điểm gồm đỉnh cột lưới.

Gần là cuối sân phía máy quay; trái/phải nhìn từ đầu gần về đầu xa. Chọn đầu B để đổi hai cuối sân và trái/phải cùng lúc (xoay 180°). Phép gán bị phản chiếu trái/phải bị từ chối với thông báo; kiểm tra lại tên điểm. Đường xanh là camera đang dùng, nét đứt là mô hình mặt sân xem trước. Sai số từng điểm mặt sân được cập nhật khi đặt điểm; sai số camera đầy đủ và cảnh báo được in sau khi giải.

Lưu `points.json` (`image_size`, `frame`, `near_baseline`, `points` chứa `name/u/v`), rồi chạy:

```console
pba reanalyze DIR --points points.json
pba reanalyze DIR --calib calib.json
```

Hai cờ loại trừ nhau. Camera được lưu trong `run.json`; lần chạy lại không cờ dùng tiếp camera này, không suy luận lại video. `calib.json` từ `pba calibrate` có thể tái sử dụng với `pba analyze --calib`. Đề xuất danh tính cũ của lần thất bại được chuyển vào `uncalibrated/` để không hiện như kết quả mới; các bảng mới rỗng đúng schema. Bộ đếm thao tác chung cũng đếm chọn vùng, đặt điểm và nút trong bước Sân; QC đo công hiệu chỉnh một lần cho mỗi vị trí máy.
