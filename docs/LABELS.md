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
pba label VIDEO --out labels.json --mode contact --run runs/MATCH
pba eval-events labels.json runs/MATCH --json eval.json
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

## Chế độ contact (AC-3.4)

`--mode contact` bắt buộc có `--run`. Màn hình là **ảnh strobe** quanh khung hiện tại: khung hiện tại làm nền, dán vào đúng chỗ vùng
bóng (bán kính 15 px, từ `ball.parquet`) của các khung −8…+8 có bóng, ghi số lệch khung (`-3`, `+5`) cạnh mỗi bóng; mã người ghi ở chân
người (`players.parquet`). Chỉ dán các điểm ảnh khác nền nên bóng của các khung không che nhau. Các **ứng viên tiếp xúc** của lần chạy
(`RUN/contacts.parquet`) có vòng đỏ khi khung hiện tại là ứng viên. Lần chạy cũ không có `contacts.parquet`: không có ứng viên, chỉ dùng
được `M` và các phím pha.

| Phím | Tác dụng |
|---|---|
| `Space` | Phát; **tự dừng ở mỗi ứng viên** (vòng đỏ) để kết luận; bấm lại để phát tiếp |
| `[` / `]` | Lùi / tiến một khung |
| `,` / `.` | Nhảy tới ứng viên trước / sau |
| `1`–`6` | Tiếp xúc vợt của A1, A2, B1, B2, A3, B3; tiếp xúc vợt đầu tiên sau `S` là cú giao → người giao của pha |
| `H` / `F` / `N` / `O` | Tay / sàn / không có tiếp xúc / bóng sân khác (hoa hay thường đều được) |
| `M` | Tiếp xúc lần chạy bỏ sót: đứng ở đúng khung tiếp xúc, `M` rồi phím kết luận → ghi ở khung hiện tại, `origin: added` (`M` lần nữa để hủy) |
| `S`, `a`/`b`, `E` | Pha bóng: bắt đầu (xóa người giao/đội thắng đang chọn); đội thắng A/B; kết thúc. `E` lại cùng pha giữ người giao/đội thắng đã ghi nếu không chọn lại |
| `C` | Pha ở khung hiện tại **đã gán đủ mọi tiếp xúc** (`contacts_complete: true`); bấm lại để bỏ. `E` lại cùng pha giữ nguyên dấu |
| `U`, `W`, `Q`, `Esc` | Hoàn tác / lưu nháp / lưu rồi đóng / đóng không lưu |

Phím kết luận (`1`–`6`, `H` `F` `N` `O`) ghi cho ứng viên gần khung hiện tại nhất, cách ≤ 3 khung; không có ứng viên nào gần thì không ghi
gì và nhắc bấm `M`; ứng viên gần đó **đã có nhãn** thì chỉ sửa được khi đứng đúng khung của nó (không ghi đè từ khung bên cạnh). Sau khi kết luận, khung **đứng yên** (không nhảy sang ứng viên sau) để đi tiếp bằng `Space` / `]` mà không bỏ qua tiếp
xúc bị sót. Dòng trên cùng cho biết ứng viên đang đứng (hoặc `no candidate`), nhãn đã ghi, và trạng thái pha (`rally open`,
`rally COMPLETE`, `no rally`). Trong chế độ contact `Shift+H/B/C` không đổi chế độ (`H` là tay, `B` là đội thắng B, `C` là pha đủ).

### Quy trình cho một pha (chủ sân)

1. Tìm cú giao: `Space` / `[` `]` tới **khung bóng chạm vợt người giao**. Bấm `S`, rồi phím người giao `1`–`6` (đó cũng là nhãn tiếp xúc
   vợt của cú giao; nếu không có vòng đỏ ở đó thì `M` trước rồi `1`–`6`).
2. Đi qua **toàn bộ pha** bằng `Space` (tự dừng ở mỗi ứng viên) và `]` (từng khung). Đừng chỉ nhảy `.` giữa các ứng viên: tiếp xúc bị
   sót nằm giữa chúng.
3. Ở mỗi ứng viên: tiếp xúc vợt → `1`–`6` theo người đánh; bóng chạm sàn → `F`; bóng trong tay (tung, thả để giao, bắt, nhặt) → `H`;
   ở đó không có gì chạm bóng (bóng bay qua) → `N`; bóng của sân khác → `O`.
4. Thấy một tiếp xúc vợt hoặc một lần chạm sàn mà không có vòng đỏ: dừng ở đúng khung đó, `M` rồi `1`–`6` hoặc `F`.
5. Hết pha (bóng chết): `a`/`b` đội thắng nếu biết, `E` ở khung cuối.
6. Chỉ khi **mọi** tiếp xúc vợt và **mọi** lần chạm sàn của pha đã gán: đứng trong pha, bấm `C` (dòng trên hiện `rally COMPLETE`).
7. Không chắc thì bỏ trống, đừng đoán; pha còn chỗ chưa gán được thì đừng bấm `C`. `W` lưu sau mỗi pha.

Khung tiếp xúc là khung bóng đổi hướng (strobe ±8 khung cho thấy hai đoạn đường bóng); lệch ±3 khung vẫn chấm đúng. Mục tiêu (ACCEPTANCE
M3): ≥ 30 pha có `C` ở mỗi clip `pirates-orlando-men` và `pirates-daytona`.

Lệnh trên máy chủ sân (PowerShell, ở thư mục repo). Nhãn lưu **ngoài repo**, cạnh video; mở lại cùng lệnh để làm tiếp:

```powershell
.venv\Scripts\pba.exe label C:\Users\MSI\Documents\Pickleball\own\pub\pirates-orlando-men\source.mp4 --mode contact --run runs\m3r5\label\pirates-orlando-men --out C:\Users\MSI\Documents\Pickleball\own\pub\pirates-orlando-men\labels.json --labeller owner
.venv\Scripts\pba.exe label C:\Users\MSI\Documents\Pickleball\own\pub\pirates-daytona\source.mp4 --mode contact --run runs\m3r5\label\pirates-daytona --out C:\Users\MSI\Documents\Pickleball\own\pub\pirates-daytona\labels.json --labeller owner
```

Nhãn là sự thật theo khung, không phụ thuộc lần chạy: một lần chạy mới chỉ đổi các vòng đỏ gợi ý; nhãn đã có vẫn dùng được (mở lại
cùng `--out` với `--run` mới).

## Chế độ verify — kiểm tra 10 phút của chủ sân (D20, QC_PROTOCOL §3d)

Mỗi milestone QC gửi một tệp mẫu (`SAMPLE.json`, khoảng 20 mục). Chủ sân chỉ trả lời từng mục: QC kết luận đúng hay sai.

```powershell
.venv\Scripts\pba.exe label C:\duong\dan\SAMPLE.json --mode verify --labeller owner
```

Mỗi mục hiện **ảnh strobe** như chế độ contact: một sự kiện (±8 khung, vòng đỏ ở chỗ QC hỏi) hoặc một cửa sổ 2 giây (cả đường
bóng, đánh số mỗi 10 khung). Dòng thứ hai là câu hỏi của QC.

| Phím | Tác dụng |
|---|---|
| `Y` / `N` / `U` | Đúng / sai / không chắc — ghi ngay và sang mục sau |
| `T` | Ghi chú một từ (gõ chữ, `Enter` để giữ), rồi `Y`/`N`/`U` |
| `,` / `.` | Mục trước / sau (để sửa câu đã trả lời) |
| `[` / `]` | Lùi / tiến một khung trong mục |
| `Q` hoặc `Esc` | Lưu rồi đóng |

Mỗi lần trả lời `Y`/`N`/`U` được lưu ngay vào `verify.json` **cạnh tệp mẫu**; mở lại cùng lệnh để làm tiếp từ mục chưa trả
lời (tệp `verify.json` của một mẫu khác bị từ chối: đổi tên nó trước). Không chắc thì `U`.

Tệp mẫu (QC viết; `run` bắt buộc, đường dẫn tương đối tính từ thư mục của tệp mẫu; một cửa sổ dài tối đa
`label.verify_max_s` = 3 s): `{"video": "...mp4", "run": "thư mục lần chạy (để vẽ strobe)", "items": [{"id": "G601", "frame": 12345,
"u": 920, "v": 410, "question": "A1 chạm vợt?"}, {"id": "W03", "frame0": 2000, "frame1": 2120, "question": "mọi tiếp xúc đều có
sự kiện?"}]}`. `verify.json`: `{"schema_version": "1.0", "sample": "SAMPLE.json", "fingerprint", "labeller", "date", "verdicts": {"G601":
{"verdict": "Y", "note": ""}}}`.

## `labels.json`, phiên bản 1.1

```json
{
  "schema_version": "1.1",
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
  "rallies": [{"start_frame": 300, "end_frame": 600, "server_id": "A1", "winner_team": "B", "origin": "keyboard",
               "contacts_complete": true}],
  "hits": [{"frame": 302, "player_id": "A1", "origin": "keyboard"}],
  "bounces": [{"frame": 320, "origin": "keyboard"}],
  "ball": [{"frame": 315, "u": 925.0, "v": 470.5, "origin": "click"}],
  "contacts": [{"frame": 302, "kind": "paddle", "player_id": "A1", "origin": "candidate"}]
}
```

Tọa độ `u,v` tính bằng pixel, gốc trái-trên. `identity` lưu **điểm chân**, `ball` lưu **tâm bóng**. Các tập đều tồn tại, rỗng nếu chưa gán.
`origin` là `click`, `keyboard` hoặc `proposal`; nó chỉ ghi cách nhập.
`contacts`: `kind` là `paddle`/`hand`/`floor`/`none`/`foreign`; `player_id` chỉ khác null với `paddle`; `origin` là `candidate`
(kết luận cho ứng viên của lần chạy) hoặc `added` (thêm bằng `M`). Mỗi khung một nhãn contact. Tệp 1.0 (chưa có `contacts`) vẫn mở
được, coi `contacts` rỗng và được nâng lên 1.1 khi lưu. `rallies[].contacts_complete` (true khi người gán nhãn đã gán mọi tiếp xúc của
pha, phím `C`) mặc định false; tệp 1.0 và tệp 1.1 chưa có khóa này mở ra là false. `server_id`/`winner_team` có thể null khi chưa rõ. Một người–khung
chỉ có một nhãn identity; hit, bounce, ball dùng một nhãn mỗi khung; rally cập nhật theo khung bắt đầu. Lưu theo thứ tự khung rồi mã người;
lưu lại không đổi nội dung cho byte giống nhau. Ghi qua tệp tạm rồi đổi tên để không để lại tệp JSON dở khi lưu.

## `pba eval-events`

`pba eval-events LABELS RUN [--json OUT]` chỉ chấm trong các pha đã gán nhãn (`rallies`, khung đầu…cuối, gồm hai đầu); không có pha nào thì
báo lỗi, không chấm (mã thoát 1). Dữ liệu: `RUN/events.parquet`, `RUN/contacts.parquet` và `contacts` trong nhãn. Ghép cặp **một–một**,
dung sai ±3 khung: xét mọi cặp trong dung sai theo |lệch khung| tăng dần (hòa: khung nhãn nhỏ hơn, rồi khung lần chạy nhỏ hơn), nhận
cặp nếu cả hai phía chưa dùng. Mỗi con số in kèm số pha và số khung nó bao phủ; các pha chồng nhau (bấm `S` lại) được gộp thành một
khoảng. Nhãn có fps khác `RUN/run.json` (video khác) hoặc `schema_version` lạ thì báo lỗi, không chấm.

- Trong **mọi pha đã gán nhãn** (mọi ứng viên ở đó đã có kết luận):
  - **Hit precision** = hit phát ra (events `hit`) ghép được với nhãn `paddle` / hit phát ra trong các pha. Hit phát ra mà trong ±3 khung
    không có nhãn nào (ứng viên bị bỏ trống) bị tính là sai; báo cáo in số hit như vậy.
  - **Hitter correct** = trong các cặp hit đã ghép, số và tỉ lệ cặp cùng `player_id`.
  - **Bảng nhầm lẫn**: hàng = `kind` của ứng viên lần chạy, cột = `kind` của nhãn (ghép một–một, mọi loại). Ứng viên không có nhãn vào cột
    `unlabelled`; nhãn không có ứng viên (thêm bằng `M`) vào hàng `no candidate`. Lần chạy cũ không có `contacts.parquet`: báo bảng không có.
- Chỉ trong các **pha `contacts_complete`** (mọi tiếp xúc ở đó đã gán; event được phép nằm ngoài mép pha tới 3 khung):
  - **Hit recall** = nhãn `paddle` ghép được với một hit / số nhãn `paddle`.
  - **Bounce recall** = nhãn `floor` ghép được với một event `bounce` / số nhãn `floor`.
  - Chưa có pha nào `C`: recall ghi `n/a` và nhắc bấm `C`.

Tỉ lệ có mẫu số 0 ghi `n/a` (JSON: null). `--json` ghi các con số trên (`hits` gồm `recall`, `bounces.recall`, `confusion`, số pha/khung).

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
