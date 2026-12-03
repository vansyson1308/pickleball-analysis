# Hướng dẫn sử dụng Pickleball Analysis 1.1.1

Tài liệu này đi qua từng màn hình của ứng dụng. Cài đặt, cập nhật, gỡ cài đặt: [`README.md`](../README.md). Đặt camera
ở sân: [`CAMERA_SETUP.md`](CAMERA_SETUP.md).

## Mở ứng dụng

Bấm đúp lối tắt **Pickleball Analysis** trên Desktop. Một cửa sổ nhỏ thu gọn xuống thanh tác vụ (nó giữ ứng dụng chạy
và ghi địa chỉ của trang) và trình duyệt mở trang **Thư viện trận**. Bấm lối tắt lần nữa thì mở lại đúng ứng dụng
đang chạy, không mở cái thứ hai. Đóng cửa sổ nhỏ là tắt ứng dụng; một phân tích đang chạy vẫn tiếp tục.

Ứng dụng chỉ mở trên chính máy này (địa chỉ `127.0.0.1`), mỗi lần mở có một mã riêng (ghi trong cửa sổ nhỏ của ứng
dụng; trình duyệt tự giữ mã, thanh địa chỉ không hiện): máy khác trong mạng không vào được.

## Thư viện trận

Mỗi dòng là một trận trong `Documents\Pickleball\tran`: ngày, video, trạng thái (đang chạy, xong, lỗi, cần bấm lại sân)
và các nút:

| Nút | Việc làm |
|---|---|
| Mở báo cáo | trang báo cáo của trận (`report.html`) |
| Xem cả trận | phim các pha nối liền (`xem_ca_tran.mp4`) |
| Clip chia sẻ: 1 … 5 | các clip dọc 9:16 (`share\`), mỗi số một clip |
| Mở thư mục | thư mục của trận trong File Explorer |
| Xem tiến độ | trang Đang chạy của trận (khi đang chạy) |
| Tiếp tục | khi lần chạy dừng vì lỗi: chạy lại, dùng lại các bước đã xong; vì chưa nhận ra sân: mở lại bước bấm sân của chính trận đó (phần nhận diện đã xong được dùng lại) |

## Trận mới

### 1. Video trận đấu

Bấm **Chọn video…** để mở hộp chọn tệp của Windows, hoặc dán đường dẫn đầy đủ của video vào ô rồi bấm **Mở**. Ứng dụng
ghi kích thước, độ dài và số khung/giây của video. Thư mục của trận được đặt tên `NĂM-THÁNG-NGÀY_<tên video>` (thêm
`-2`, `-3` nếu trùng).

### 2. Sân

Phần mềm cần biết sân nằm ở đâu trong hình trước khi chạy lâu:

1. Kéo thanh **Khung hình** tới lúc sân thấy rõ, không ai đứng che vạch, rồi bấm **Dùng khung này**.
2. Chọn tên điểm trong danh sách, bấm đúng chỗ đó trên ảnh (phóng to để bấm chính xác). Bấm **ít nhất 6 điểm ở nhiều
   phía sân**: bốn góc sân, các điểm của vạch bếp (kitchen) và đường giữa, và **đỉnh cột lưới** nếu thấy — điểm trên
   cao giúp tính camera chính xác hơn nhiều.
3. Bấm **Giải sân**. Phần mềm vẽ lại toàn bộ đường sân lên ảnh từ camera nó tính được và ghi sai số (trung bình và
   lớn nhất, tính bằng điểm ảnh).
4. Nếu đường vẽ lại trùng vạch sân và sai số trung bình đủ nhỏ (trang ghi ngưỡng; mặc định 6 px), nút **Dùng sân
   này** sáng lên: bấm nó. Nếu không, sửa điểm bấm sai (thường là nhầm trái / phải hoặc nhầm vạch gần / xa) rồi giải
   lại. Giải lại thì phải bấm **Dùng sân này** lần nữa. Lưu ý của phần giải sân hiện bằng tiếng Anh.

### 3. Tên người chơi (không bắt buộc)

Phần mềm đặt mã cho bốn người chơi khi phân tích: đội A là A1, A2; đội B là B1, B2. **Đội A** là đội ở đầu sân gần
camera trong pha đầu tiên có đủ bốn người. **Số 1** là người ở ô bên phải của chính đội mình khi nhìn về lưới, **số 2**
ở ô bên trái — trên hình: A1 bên phải, A2 bên trái; B1 bên trái, B2 bên phải (đội B quay mặt về camera). Gõ tên theo quy
tắc đó; tên hiện trong báo cáo thay cho mã. Bỏ trống cũng được.

### 4. Phân tích

Bấm **Phân tích**. Ứng dụng chuyển sang trang **Đang chạy**.

## Đang chạy

Trang liệt kê các bước và đánh dấu bước đã xong, bước đang chạy, bước đang chờ:

1. Nhận diện người, bóng, sân (lâu nhất) · 2. Lập bảng số liệu · 3. Tư thế · 4. Phân tích kỹ thuật · 5. Ảnh kỹ thuật
· 6. Clip từng pha · 7. Phim cả trận · 8. Báo cáo · 9. Kiểm tra · 10. Clip chia sẻ

Dưới danh sách là thời gian đã chạy và, khi máy đã phân tích xong một trận trước đó, ước tính cho cả lần chạy (theo
tốc độ của lần trước trên máy này). Có thể đóng trình duyệt hoặc cửa sổ ứng dụng: phân tích vẫn chạy, và máy không tự
ngủ cho tới khi xong. Mở lại lối tắt để xem tiếp. Khi xong, các nút của trận hiện ra.

Nếu lần chạy dừng ở trạng thái "cần bấm lại sân", bấm **Tiếp tục**: ứng dụng mở lại bước bấm sân của chính trận đó,
bấm lại sân cẩn thận hơn rồi **Phân tích** (phần nhận diện đã xong được dùng lại). Nếu dừng ở "lỗi", trang ghi lỗi
(chi tiết trong `run.log` ở thư mục của trận); bấm **Tiếp tục** để chạy tiếp.

## Trang báo cáo

- **Trang bìa** — video, độ dài, hai đội, nút **▶ Xem cả trận** và mục lục: bấm một mục để tới phần đó.
- **Tóm tắt trận đấu** — dòng **Độ tin cậy** đầu tiên: lần phân tích chắc chắn tới đâu (bao nhiêu pha rõ, có nhận đúng
  người không); khi độ tin cậy thấp, đọc các con số thận trọng hơn. Rồi tỉ số (ước tính từ video), dải **Diễn biến**
  (mỗi ô một pha, màu của đội thắng pha, xám là chưa rõ) và tỉ lệ thắng điểm của hai đội.
- **3 điều cần sửa** — ba thẻ, mỗi thẻ ghi người chơi, điều cần sửa và con số so với mục tiêu. Nút
  **▶ Xem lỗi** mở hộp xem lại: video phát từng lúc xảy ra lỗi (có lớp phủ để nhận ra người chơi), mỗi lúc phát hai
  lần; **◀ Trước** / **Sau ▶** chuyển lúc, **Chậm 0,5×** phát chậm, **Đóng** để thoát. Xem trước buổi tập để chắc lỗi
  đúng là lỗi.
- **Điều đang làm tốt** — những chỉ số đạt hoặc vượt mục tiêu.
- **Thẻ cầu thủ** — từng chỉ số của từng người, với vạch mục tiêu và định nghĩa. Chỉ số ghi «chưa kiểm chứng» là cách
  đo chưa được đối chiếu trên video: chỉ để tham khảo, không tính vào điều cần sửa hay làm tốt. Phần **Cách đo** ngay
  sau ghi định nghĩa từng chỉ số.
- Các phần chi tiết (đội hình, cú đánh, giao và trả giao, bản đồ lỗi, bóng bổng và tăng tốc, bản đồ nhiệt, danh sách
  pha, kỹ thuật và khung hình kỹ thuật, chất lượng dữ liệu) đều mở sẵn.
- **In hoặc lưu PDF** — trong Chrome hoặc Edge bấm Ctrl+P, chọn "Lưu dưới dạng PDF" và bỏ chọn "Đầu trang và chân
  trang" (trong "Cài đặt khác"): trang ngang 960 × 540 pt (khổ trình chiếu 16:9), trang bìa trước, mỗi phần từ một trang
  mới (riêng «Điều đang làm tốt» in cùng trang với «3 điều cần sửa»), có số trang ở mọi trang sau bìa; phần nào sang
  trang sau thì trang đó lại có tên phần, bảng dài vẫn có hàng tiêu đề.

## Clip chia sẻ

Mỗi clip trong `share\` là một pha (những pha có nhiều cú đánh nhất), khung dọc 1080 × 1920 đi theo pha bóng, có lớp
phủ (vòng và mã người chơi, đường bóng, điểm rơi) và nhãn "Pha N" ở góc dưới bên trái. Gửi được thẳng qua Zalo,
Messenger. Hãy hỏi người trong hình trước khi chia sẻ ra ngoài CLB.

## Kiểm tra máy

Khi có gì không chạy, mở PowerShell và chạy:

```powershell
& "$env:LOCALAPPDATA\PickleballAnalysis\.venv\Scripts\pba.exe" doctor
```

Mỗi dòng là một phần: phiên bản, Python, torch và GPU, nhiệt độ GPU (≥ 85 °C: máy cần làm mát, đặt nơi thoáng, vệ sinh
quạt), ffmpeg và bộ mã H.264, từng mô hình (đúng hay thiếu), ổ đĩa trống. Dòng "LỖI:" phải sửa trước khi phân tích;
dòng "Cảnh báo:" thì vẫn dùng được (ví dụ máy không có GPU chỉ chạy chậm hơn). Thường chạy lại `install.ps1` là sửa
được lỗi thiếu mô hình hay thiếu ffmpeg.

Khi ứng dụng tự đóng hay báo lỗi, xem `Documents\Pickleball\tran\app.log`: lúc mở, lúc đóng và mọi lỗi của ứng dụng
(không ghi mã phiên). Lỗi của một lần phân tích nằm ở `run.log` trong thư mục của trận.

## Câu hỏi thường gặp

- **Video quay bằng điện thoại được không?** Được, nếu điện thoại đặt cố định trên giá, nhìn thấy cả sân, không zoom và
  không xoay trong trận (xem `CAMERA_SETUP.md`).
- **Đánh đơn?** Phiên bản này làm cho đánh đôi.
- **Đặt tên người chơi sau khi chạy?** Phiên bản này chưa có nút cho việc này trong ứng dụng: dùng trang xem lại trong
  PowerShell, `& "$env:LOCALAPPDATA\PickleballAnalysis\.venv\Scripts\pba.exe" review "<thư mục của trận>"` (thêm
  `--help` để xem các bước), hoặc phân tích lại video như một trận mới với tên ở bước 3 (nhận diện lại từ đầu).
- **Ổ đĩa đầy?** Mỗi trận nằm trọn trong một thư mục của `Documents\Pickleball\tran`: xoá thư mục của trận cũ không
  ảnh hưởng trận khác.
