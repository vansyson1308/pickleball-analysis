# Bản tư vấn kỹ thuật — dự án phân tích video pickleball (08/11/2026)

Người viết: cố vấn kỹ thuật (Claude). Đã đọc toàn bộ: SPEC, ACCEPTANCE, HANDOVER_M2, M2_identity, STATUS (bảng milestone, Open findings vòng 15–17, toàn bộ QC log, Questions), COACHING_DIGEST, RULES_DIGEST, CAMERA_SETUP, MANIFEST, own1_gt_README; bốn cuốn sách (Art of Pickleball 218 tr., USAP 2026 96 tr., Mark Price 33 tr., Study Guide 4 tr.); cấu trúc repo trên máy anh. Quy ước trích dẫn: `AoP p.N` = số trang in trong sách (trang PDF = N + 22); `USAP x.y` = số luật 2026; `STATUS §…` = mục trong STATUS.md.

## Tóm tắt

1. M2 không kẹt vì thuật toán yếu. Nó kẹt vì tiêu chí nghiệm thu đổi từ "HLV dùng được" thành "thắng mọi cảnh mô phỏng QC nghĩ ra". Vòng 3 (07/11) đã **đạt AC‑2.4 trên video thật**: phủ 95,1 %, 197/197 danh tính đúng (STATUS, QC log vòng 3). 14 vòng sau đó chạy theo ~70 cảnh mô phỏng về HLV, khán giả, áo cùng màu — rồi thiết kế lại và mất 12–22 điểm phủ trên dữ liệu thật.
2. Khuyến nghị chính: **chọn C** (HLV bấm chọn 4 người đầu buổi và người vào thay), đặt lên nền tracker chuẩn (tracklet sạch + ReID + gán có ràng buộc theo từng pha bóng). Không tiếp A. Không quay về B nguyên trạng, nhưng lấy lại tinh thần của B: đơn giản, cục bộ, reset mỗi pha.
3. Đóng băng tiêu chí: đo trên video thật đúng chuẩn camera, theo khung trong pha bóng; mô phỏng chỉ là regression guard với ≤ 10 cảnh cố định. Bỏ gate hiệu chuẩn P2, bỏ sweep 100 %, bỏ các cảnh camera 1,48 m.
4. Việc chặn đường lúc này là **dữ liệu**, không phải code: quay 3 buổi đúng chuẩn trong tuần này, gán nhãn thưa bằng tay (danh tính 1 khung/5 s, biên pha, 30 pha có sự kiện).
5. Rủi ro lớn nhất trên đường tới dashboard là **bóng (M3)**, không phải người. Chạy M3 song song ngay, dùng ID từ roster của HLV. 30 fps làm được nếu ánh sáng tốt và shutter nhanh; 60 fps tốt hơn, không bắt buộc.
6. Dashboard MVP: 8 KPI xoay quanh cú thứ 3, lên vạch bếp, lỗi tự đánh hỏng, pop‑up, speed‑up, độ sâu giao/trả giao, khoảng cách đồng đội, vùng chuyển tiếp; kèm **clip theo pha bóng** (giá trị huấn luyện cao hơn mọi con số). Hoãn KPI pose; bỏ quãng đường/tốc độ khỏi báo cáo.
7. Quy trình: 1 vòng = 1 giả thuyết = 1 thay đổi; tiêu chí đóng băng theo milestone; QC chỉ phán xử, không đồng thiết kế; con người quyết sản phẩm và dữ liệu.
8. Rủi ro chưa ai nói: ánh sáng trong nhà và shutter; GT do chính agent QC tự làm (tự kiểm 75 % khớp) rồi tự chấm; chưa có HLV thật nào nhìn báo cáo; STATUS 143 KB nuốt context agent mỗi vòng.

## 0. Kết quả đối chiếu digest với sách gốc (Bước 1)

COACHING_DIGEST nhìn chung trung thực với sách; các con số 80 % bóng về giữa (AoP p.122), 75 % pha kết thúc bằng lỗi (AoP p.95), 10 ft giữa hai đồng đội (AoP p.126), "dừng lại là chưa đủ" (AoP p.62), không lùi bước (AoP p.73) đều đúng. Sai và sót đáng kể:

| # | Vấn đề | Thực tế trong sách |
|---|---|---|
| 1 | "Reset" và "3 O" gắn với AoP 54–60 | AoP không có từ "reset". Drop volley của AoP là cú **tấn công** (bóng ngắn khi đối thủ ở cuối sân, AoP p.54, A‑9). Reset/3 O chỉ có ở Mark Price §4 (PDF tr.17–18). SPEC §5.7 định nghĩa reset đang trộn hai khái niệm. |
| 2 | Pop‑up = "cú nhẹ … rơi ngoài NVZ" (SPEC §5.7) | AoP định nghĩa pop‑up theo **độ cao đánh được**, gồm cả dink quá cao rơi trong NVZ (AoP p.57, p.87; MP tr.17). K10 đang đo sai hiện tượng. |
| 3 | Cú thứ 3: digest chỉ nói drop | AoP xếp **drive** sâu vào chân là lựa chọn số 1 khi đối thủ còn ở cuối sân (p.102, 104); drop chỉ xếp đầu khi đối thủ đã lên vạch (p.106). K5 cần tách theo vị trí đội trả giao lúc chạm bóng. |
| 4 | Serve legality trích "Rules 7.C" | Đúng theo luật 2026 (7.C.1–7.C.3 cho **volley serve**), nhưng luật đi kèm từ "clearly" (nghi ngờ nghiêng về người giao) và không áp dụng cho drop serve (7.D). Trong sách: AoP p.1, 31 (phụ lục A‑10 dùng số luật cũ). |
| 5 | "NVZ stance 6–12 in [AoP 67]" | Nội dung đúng, trang sai: AoP p.93. "Bend knees not waist [AoP 61–62]": p.61 là "giữ đầu yên"; nguồn chính là p.25, 47. Early preparation chỉ gắn với MP, nhưng AoP cũng có (p.28, 41, 44, 54). |
| 6 | Các ngưỡng số (serve ≤ 1 m, transition 2,13–5,0 m, knee 140–170°, split 2,5 m, at‑line 0,6 m, speed < 1 m/s) | Không có trong sách. Sách chỉ cho hai con số: 0,15–0,30 m sau vạch bếp và 10 ft giữa đồng đội. Giữ được, nhưng ghi rõ là ngưỡng dự án. |
| 7 | Sót | Chất lượng quyết định tấn công theo độ cao bóng (chỉ tấn công bóng cao hơn lưới, không bỏ smash: AoP p.46, 89, 112, 118); volley thay vì lùi đánh bounce ở vạch (p.89, 91, 95); tỉ lệ dink chéo sân (p.57, 90); người giao ở lại baseline đến khi có return (p.70, 86, 93); lỗi momentum NVZ sau volley (p.4; USAP 11.A.2) — SPEC chỉ kiểm chân tại lúc chạm bóng. |

RULES_DIGEST: số luật 2026 đều đúng, không còn số cũ. Sai và sót quan trọng cho hệ thống:

| # | Vấn đề | Luật 2026 |
|---|---|---|
| 1 | "FAULT / REPLAY(UNCERTAIN) / OK [20.E.2]" áp cho mọi tình huống | 20.E.2 chỉ cho trọng tài, chỉ cho giao bóng. Line call không chắc ⇒ **IN**, pha tiếp tục (8.D, 8.E). Lỗi NVZ/chân chỉ replay khi hai đội bất đồng (9.B.3.b). Lỗi khác do chính người phạm tự nhận (9.B.4). Vậy đầu ra 3 mức chỉ dùng cho **cờ báo**, không dùng để kết thúc pha bóng. |
| 2 | NVZ momentum "cuốn người vào bếp" | Quá hẹp: bất cứ thứ gì tiếp xúc với người volley (vợt, mũ, **đồng đội**) chạm NVZ (11.A.1); momentum chạm vào vật đang chạm NVZ, kể cả sau bóng chết (11.A.2); phải đặt lại cả hai chân ngoài vạch (11.A.3). |
| 3 | "Game to 11 [15.C]" | 15.C là luật giải đấu; 4.B không ấn định số điểm, Sec. 1 nói "typically 11". Để cấu hình được (11/15/21, win‑by‑1 trong team play, game 7 điểm). |
| 4 | Người giao đầu sau side‑out "đúng vị trí phải/trái" | 5.B.2: luôn là người đứng **đúng ô bên phải** theo điểm đội. Dùng được làm kiểm tra parity mạnh hơn. |
| 5 | Sót cho M4 | Bóng chạm đối thủ trước khi chạm đất là cú trả hợp lệ, không bao giờ "out" (10.C); giao bóng trúng người nhận trước khi chạm đất = lỗi **người nhận** (7.E.3–7.E.5); bóng nảy ngược về qua lưới (13.I.2) phá giả định "net_cross = đổi dấu Y" và "gán hit cho người gần nhất đúng bên"; ATP (13.C) qua lưới ngoài cột → net_clearance vô nghĩa; đánh trượt không phải lỗi (10.E); bóng out không ai gọi mà đánh tiếp thì vẫn sống (8.F.3); drop serve được nảy bất kỳ đâu trước khi đánh (7.D.3–7.D.4) → bộ phát hiện bounce phải bỏ các bounce trước serve; replay (hinder 9.C, bất đồng 9.B.3.b) không điểm, không đổi người giao; người giao đầu có thể đổi giữa các game (21.F.3); kỹ thuật foul đổi điểm (22.E.1). SPEC thiếu outcome `replay`/`stoppage` và `fault_serve_*`. |
| 6 | Hình học | NVZ tính đến **mép ngoài** vạch 2 in (3.A.2, 3.A.4.c). Model keypoint có thể đánh dấu tâm vạch → lệch hệ thống 2,5–5 cm; phải ghi rõ và bù. |

Study Guide: ngoài "let" (không còn tồn tại: 7.E, 13.A), còn sai ở "không được nảy bóng trước serve" (drop serve 7.D), "swing trượt = lỗi" (10.E), "đội nhận không bao giờ đổi vị trí" (5.B.4), kích thước vợt (3.D.2). Chỉ nên dùng cuốn này làm từ vựng, không dùng cho luật.

## 1. Chẩn đoán

Đồng ý với 5 nguyên nhân ở HANDOVER §4, nhưng chúng là **triệu chứng**. Ba nguyên nhân gốc QC chưa nêu, hoặc nêu nhẹ:

**1a. Bài toán được đặt sai: "ai là người chơi" là quyết định sản phẩm, không phải bài toán thị giác.** Vòng 1–3 đã giải bài toán thật: trên own1 vòng 3 đạt 95,1 % phủ, 197/197 danh tính đúng, không khán giả nào bị gán ID (STATUS, QC log vòng 1–3, AC‑2.4 PASS). Phần hụt còn lại QC đã đánh dấu BLOCKED‑BY‑FOOTAGE (người xa bị người gần che 9,3 s vì camera 1,48 m). Từ vòng 4, mỗi vòng QC thêm 9–13 cảnh "HLV đi lại 1,5 m sau baseline", "áo cùng màu trao tay trong 0,5–1 s", "đổi sân cùng lane", và ghi rõ các test "all fail on <commit hiện tại>" — tức là test được viết để làm hỏng bản hiện có. Đến vòng 7 AC‑2.1 có hàng chục họ cảnh (ACCEPTANCE AC‑2.1 dài một trang). Trong thực tế CLB, HLV bấm 4 người trong 10 giây là xong; hệ thương mại cũng không tự quyết điều này: PB Vision để người dùng tag người chơi vào từng game (xem Nguồn); SwingVision cũng để người dùng xác định mình là ai (theo hiểu biết của tôi, chưa kiểm chứng lại). Dự án đã tiêu 14 vòng để tự động hoá một cú bấm.

**1b. Vòng lặp tự củng cố giữa simulator và gate.** QC sở hữu cả simulator (dữ liệu "huấn luyện" gián tiếp) lẫn gate; R15 bắt buộc rút tham số chỉ trên scenegen; P2 đòi hiệu chuẩn log‑LR trong ±0,1 từng bin **trên dữ liệu mô phỏng**. Đó là định nghĩa của overfit vào simulator. QC thừa nhận 4 gate của mình sai (STATUS vòng 15: "the fourth gate of mine that was wrong"; rút gate vòng 10 và 11). Builder còn phải tự nuôi scenegen của riêng mình (R16.4) → hai simulator, không simulator nào giống own1.

**1c. Chọn phương pháp đói dữ liệu trong dự án không có dữ liệu.** M2_identity §2 chọn min‑cost path cover toàn phiên với chi phí là log‑likelihood ratio hiệu chuẩn, cộng Viterbi vai trò. Đây là hướng nghiên cứu đúng nếu có vài trăm phút video có nhãn; với một clip 330 s không nhãn danh tính, mọi "hiệu chuẩn" đều là hiệu chuẩn vào simulator. Hệ quả chính là điểm 1 của HANDOVER: bài toán toàn cục làm mọi bằng chứng mới lan khắp phiên. Ngược lại, pickleball **tự reset mỗi 10–20 s** (mỗi pha bóng bắt đầu ở vị trí giao bóng cố định); không cần giải toàn phiên.

Thêm ba điểm quy trình:
- 17 vòng trong 48 giờ, builder thay giữa đường vì hết ngân sách phiên (STATUS vòng 14), STATUS 143 KB nạp lại mỗi vòng: không ai có chỗ để lùi lại nhìn tổng thể. HANDOVER chính là lần lùi lại đầu tiên.
- Không ai đo **độ nhạy của KPI với lỗi danh tính**. Nếu đã đo (mục 3 dưới), sẽ thấy 0,95 hay 0,82 phủ chỉ đổi KPI vài phần trăm.
- Chưa có người thật (HLV) nhìn một output nào. Toàn bộ "đúng/sai" đến nay do agent QC tự gán nhãn (own1_gt_README: tự kiểm 6/8 = 75 % khớp ±2 khung) rồi tự chấm.

Repo: m2‑redesign (190 commit) **đã có trên GitHub** (tôi kiểm tra `git ls-remote`), không có rủi ro mất. Checkout trên máy anh đang ở `origin/m2` (vòng 6) với sửa đổi chưa commit — không ảnh hưởng.

## 2. Hướng kỹ thuật cho M2

**Chuẩn ngành hiện nay** cho camera cố định, ít người: tracking‑by‑detection — detector người → tracker online (ByteTrack/BoT‑SORT, có sẵn trong Ultralytics; hoặc BoxMOT với BoT‑SORT/Deep OC‑SORT + OSNet) → **hậu xử lý nối tracklet offline** bằng ngoại hình + cổng không gian (GTA 2024: +9 đến +12 IDF1 khi đặt lên ByteTrack ở SoccerNet/SportsMOT; McByte++ 2026 cùng hướng, ReID chỉ chạy khi tracklet mới bắt đầu) → gán vào roster đã biết. Bài toán của anh **dễ hơn SportsMOT nhiều**: 4 người, 2 mỗi bên lưới, camera cố định, đổi sân chỉ giữa game.

**Khuyến nghị: C, triển khai như sau ("C+", giữ L1 của thiết kế mới, bỏ L2–L4):**

1. Đầu vào từ HLV, một lần mỗi buổi: bấm 4 người trên 1 khung (và bấm người vào thay khi có), nhập đội nào giao trước. Sinh **gallery ngoại hình** cho mỗi slot (HSV torso/legs hiện có + OSNet x0.25 nếu GPU rảnh; OSNet nhỏ, chạy tốt trên 4 GB).
2. L1 tracklet sạch giữ nguyên (candidates, cut‑box feet, Kalman mét, descriptor theo block cục bộ — phát hiện F‑M2‑47 là đúng). Hoặc thay bằng BoT‑SORT của Ultralytics để bớt code tự viết; chọn cái nào có số liệu tốt hơn trên own1 sau 1 vòng.
3. **Gán có ràng buộc theo từng pha bóng**: trong mỗi cửa sổ pha (serve → bóng chết; lúc đầu dùng phân đoạn hoạt động đơn giản, sau dùng M3/M4), các tracklet có chân trong sân + lề được gán vào 4 slot bằng Hungarian với chi phí = khoảng cách ngoại hình tới gallery + liên tục vị trí so với pha trước + ràng buộc 2 người/bên lưới, đội cố định trong game. Tracklet không được gán = không phải người chơi. Không còn câu hỏi "có phải người chơi không".
4. Giữa các pha không đánh giá, không xuất KPI; đầu mỗi pha **re‑anchor** theo gallery. Lỗi danh tính không thể lan quá một pha.
5. Đổi sân: tín hiệu từ ScoreEngine (hết game) hoặc HLV bấm; đổi phía đội, re‑anchor bằng ngoại hình. Người vào thay: slot mới A3/B3 theo quyết định 07/11.
6. Mỗi pha xuất **độ tin cậy danh tính**; báo cáo liệt kê pha tin cậy thấp để HLV bấm đổi A1↔A2 (một cú bấm). Người sửa 2 % cuối cùng, không phải thuật toán.
7. Giữ bất biến I1–I3 làm self‑check runtime (M2_identity §3 là phần tốt nhất của thiết kế mới).

Vì sao hợp ràng buộc: không cần huấn luyện (ít nhãn); GPU 4 GB đủ; dùng nội bộ nên một cú bấm của HLV chấp nhận được; logic ít tầng, ít luật tương tác → agent dễ viết và dễ kiểm; đánh giá theo pha khớp với cách HLV dùng.

Vì sao không A: ghép cục bộ vào bài toán toàn cục không xoá được ghép nối (HANDOVER §4.1); cần likelihood hiệu chuẩn → cần dữ liệu không có. Vì sao không B nguyên trạng: 20 luật greedy không đảo được, 90 tham số (M2_identity §1). Nhưng B đạt 0,942/0,972 cho thấy hướng đơn giản + roster là đủ; C+ chính là B bỏ 20 luật nhờ roster, cộng L1 sạch.

Che khuất người xa (lý do mất phủ chính trên own1): phần lớn biến mất khi camera ≥ 3,5 m (mục 6). Phần còn lại: để slot trống, nội suy ≤ 1 s, KPI tính với cờ "có dữ liệu". Không cứu bằng cơ chế mới.

## 3. Mức "đủ tốt" cho v1

Độ nhạy KPI với lỗi danh tính (ước tính của tôi, nên kiểm bằng cách tiêm lỗi vào GT):
- KPI theo cú đánh (K1, K2, K5, K8, K10–K13): cần đúng **người đánh tại khung chạm bóng**. Nút thắt thật ở đây là gán cú đánh cho người (M3) khi 4 người đứng trong 2–3 m ở vạch bếp, không phải tracking.
- KPI vị trí (K3, K4, K6, K18–K21): cần 4 vị trí tại vài thời điểm mỗi pha. Đổi nhầm A1↔A2 vài giây chỉ lệch KPI cá nhân; KPI đội (K4, K18, K19) miễn nhiễm.
- K15–K17 nhạy nhất với đổi nhầm nhưng giá trị huấn luyện thấp (mục 7).
- Với 100–200 pha/buổi, 5 % khung sai ngẫu nhiên tạo nhiễu nhỏ hơn biến thiên tự nhiên giữa hai trận; xu hướng qua ≥ 5 trận vẫn đọc được. Sai **hệ thống** (luôn nhầm khi hai người stack) mới nguy hiểm → cần nhãn tại khung chạm bóng để phát hiện.

Đề xuất cho ACCEPTANCE:

| Hành động | Tiêu chí |
|---|---|
| Giữ | AC‑2.2 (sai số vị trí), AC‑2.3 (≤ 2/bên, ≤ 8 m/s), I1–I3, probe_scaling ≤ 60 s. |
| Định nghĩa lại AC‑2.4 | Trên video đúng chuẩn camera: ≥ 90 % khung trong pha có đủ 4 người (95 % là mục tiêu v2); danh tính đúng ≥ 95 % trên **≥ 200 mẫu tại khung chạm bóng và khung đối thủ chạm bóng** do người gán; đội đúng ≈ 100 %; không người ngoài nào có ID trong pha. Người duyệt: chủ dự án/HLV, không chỉ agent. |
| Thu nhỏ AC‑2.1 | Đóng băng ≤ 10 họ cảnh làm regression (crossing, stack switch, end change, nhiễu 2/8 px, 1 HLV đứng, 1 khán giả, 1 thay người, recall detector thấp). IDF1 ≥ 0,95 ở đó. Không thêm cảnh giữa milestone. |
| Bỏ | Gate hiệu chuẩn P2, sweep 100 % (giữ "không tệ hơn baseline" làm thông tin), probe_lowcam và mọi cảnh camera 1,48 m (camera dưới chuẩn không phải mục tiêu), áo cùng màu trao tay 0,5–1 s, HLV đi trong drill 3 người (với roster thì tầm thường). |
| Thêm | Độ tin cậy danh tính mỗi pha + đường sửa tay; smoke end‑to‑end trên video thật ở mọi milestone; gate "HLV thấy hữu ích" cho M5/M7 (HLV chấm 3 báo cáo). |
| Tạm gác | Mọi [OWN] cho đến khi có video chuẩn; AC‑3.5, AC‑6.3. |

## 4. Đánh giá và dữ liệu

Mô phỏng: giữ cho vật lý bóng, hiệu chỉnh camera, ScoreEngine, regression. Không bao giờ là cơ sở duy nhất của một tham số. Việc QC đo own1 (0,05 split/s, jump median 0,48 m) là đúng cách — simulator phải khớp các thống kê đo được này, không phải ngược lại.

Video thật: ≥ 3 buổi × 20–30 phút (≈ 150–250 pha), 2 ngày khác nhau, ít nhất 1 buổi có thay người và đổi sân. Nhãn **thưa**, ưu tiên theo thứ tự:

| Nhãn | Cách | Chi phí/buổi (ước tính) | Dùng cho |
|---|---|---|---|
| Danh tính: 1 khung mỗi 5 s trong pha, 4 cú bấm | công cụ bấm + phím tắt | ~250 khung, ~1,5 h | phủ, danh tính với CI ±1,5 % |
| Biên pha, đội thắng, người giao | nghe tiếng hô điểm, scrub | ~1 h | M4, K24, kiểm parity |
| Hit (khung + người) và bounce cho 30 pha | pipeline đề xuất, người sửa | ~3 h | M3, gán cú đánh |
| Tâm bóng 2–3 k khung | detector hiện có đề xuất, người sửa | ~3–4 h (1 buổi là đủ) | train TrackNet |

Tổng ~8–9 h/buổi; 3 buổi ≈ 25 giờ người, 2 người làm trong 2 tuần là thực tế. Công cụ: CVAT tự host (miễn phí, có track/nội suy, phím tắt) hoặc Label Studio cho điểm danh tính và tâm bóng; `pba label` theo kế hoạch cho sự kiện (bước khung, phím tắt theo người). Nguyên tắc: **agent đề xuất, người quyết**; GT do agent tự làm (tự kiểm 75 %) không đủ làm thước đo.

Thống kê: 50 khung × 4 nhãn ở 96 % cho CI ±2,7 % — đủ làm sanity check, không đủ để phân biệt 0,94 với 0,97.

## 5. Thứ tự milestone

Có, đi song song ngay. Dùng ID từ roster HLV (mục 2) để M3–M5 không bị chặn. Rủi ro trên đường tới dashboard, xếp theo mức:

1. **Bóng**: own1 chỉ có box bóng ở 49,7 % khung với detector gốc (STATUS M1 PASS); bóng xa 3–4 px sau lưới (own1_gt_README). Đây là long pole: 18/24 KPI cần bóng.
2. **Gán cú đánh cho người** ở vạch bếp: 4 người trong 2–3 m, 15–30 cú trong 10–20 s (own1_gt_README). Cần vị trí vợt/cổ tay, hướng đổi của bóng, và luật 13.I.2/10.C (mục 0).
3. **Phân loại cú** cần 3‑D (dink/drop/reset/pop‑up): một camera dọc trục sân ước lượng chiều cao bóng mềm kém; sai số net_clearance ±10–20 cm (suy luận). Phân loại theo vùng rơi + tốc độ + độ cao thô là đủ cho MVP.
4. Danh tính: xử lý được bằng mục 2.
5. Pose/kỹ thuật: người xa quá nhỏ, người gần bị cắt; chỉ khả thi bên gần và với camera thứ hai.

30 fps: làm được điểm rơi, cấu trúc pha, số cú, thời gian lên vạch. Giới hạn: ±1 khung = 33 ms ≈ 0,5 m đường bóng ở 15 m/s (drive ~15–18 m/s, serve 10–18 m/s theo pickleballscience.org); bóng qua lưới và chạm đất giữa hai khung → phải nội suy từ fit vật lý. 60 fps giảm nửa các sai số này. Quan trọng hơn fps là **shutter**: 1/60 s ở 15 m/s cho vệt mờ 25 cm; cần ≤ 1/500 s → cần ánh sáng. Model bóng: TrackNetV3 (3 khung, nền trừ) fine‑tune từ trọng số tennis/badminton với 2–3 k khung nhãn; benchmark RacketVision 2025 cho thấy mô hình nền (background median) giảm sai số định vị >50 % — áp dụng được vì camera cố định. GTX 1650 train được ở 512×288, batch nhỏ, vài giờ.

## 6. Phần cứng và quay phim

Một camera **đủ cho v1** (8 KPI mục 7, điểm rơi ±0,3 m ở sân xa khi camera ≥ 3,5 m, số cú, pha, điểm, heatmap). Không đủ cho: net clearance cú mềm ±5 cm, line call sát, serve legality (vợt dưới cổ tay, bóng dưới eo), gập gối người xa, tốc độ bóng ±10 %. Camera thứ hai (bên sân tại cột lưới, 3–4 m, sync bằng tiếng vỗ tay) là bước tăng chính xác lớn nhất cho 3‑D và kỹ thuật — để sau v1.

Đặt camera (bổ sung CAMERA_SETUP):
- Điều kiện "mép lưới nằm dưới baseline xa" tương đương h > 0,914·(13,41 + d)/6,7 với d = khoảng cách sau baseline (suy luận hình học của tôi): d = 4 m → h > 2,37 m. own1 (1,48 m, d 3,6) không đạt, nên nửa sân xa chỉ còn ~4 px/m (own1_gt_README). Ở 4–5 m cao, 1080p, hFOV 80°: ~20–25 px/m — tốt hơn 5–6 lần.
- Khuyến nghị: 3,5–5 m cao, 3–5 m sau baseline, giữa trục sân; 1080p60 nếu ánh sáng cho phép, không thì 1080p30; **khoá exposure và focus**, shutter ≤ 1/500 s; tắt ổn định hình (EIS cắt/dịch khung); hFOV 70–90° chế độ linear, không fisheye; một file mỗi game; bấm quay trước serve đầu.
- Điện lưới Việt Nam 50 Hz: đèn LED có thể gây sọc ở 60 fps; thử 50 fps/25 fps nếu thấy nhấp nháy.
- Thử trước khi mua: điện thoại hiện có trên cột 4 m, 1080p60, khoá exposure. Nếu bóng còn vệt dài → ánh sáng là vấn đề, không phải camera.

Thiết bị (giá ước tính, cần kiểm): action cam GoPro Hero 12/13 hoặc DJI Osmo Action 4/5 (linear FOV, 1080p60/120, cấp điện USB‑C) ~7–12 triệu; cột/giá 4–5 m ~1–2 triệu; thẻ 256 GB, pin dự phòng. Phương án cố định rẻ hơn: IP camera PoE 4K (Hikvision/Dahua 8 MP) ~2–4 triệu + đầu ghi — tốt cho vị trí người, kém hơn cho bóng vì nén và 25 fps, ít kiểm soát shutter.

## 7. Dashboard cho HLV đánh đôi trình độ cao

MVP 8 KPI theo ưu tiên (số trang = trang in AoP):

| # | KPI | Lý do huấn luyện | Dẫn chứng |
|---|---|---|---|
| 1 | **Lên vạch bếp**: thời gian tới vạch, % pha đội lên trước, và "đã đứng vững + vợt lên" lúc đối thủ chạm bóng (gộp K3, K4, K20) | "Đội giành vị trí này trước ở thế mạnh nhất để thắng pha"; "dừng lại là chưa đủ" | AoP p.93, 62, 74, 126 |
| 2 | **Lỗi tự đánh hỏng** theo loại (lưới/out) × vùng (baseline/chuyển tiếp/vạch) × loại cú; "cú nào làm mất điểm" (K11 + K12 đơn giản hoá) | 75 % pha kết thúc bằng lỗi, 75 % lỗi ở baseline vào lưới/out; "hạn chế lỗi là chiến thuật quan trọng nhất" | AoP p.95–96 |
| 3 | **Cú thứ 3**: drop/drive/lob × vị trí đội nhận lúc chạm × kết quả (K5 định nghĩa lại) | Drive sâu là lựa chọn 1 khi đối thủ còn sau; drop khi họ đã lên | AoP p.88, 102–106 |
| 4 | **Pop‑up / bóng cho đối thủ tấn công** theo độ cao (kể cả dink cao) và tỉ lệ bị trừng phạt (K10 định nghĩa lại) | Pop‑up là thứ phải tránh nhất; dink cao bị smash là lỗi phổ biến nhất | AoP p.57, 87; MP tr.17 |
| 5 | **Speed‑up**: tấn công bóng trên/dưới mép lưới + tỉ lệ thắng; smash bỏ lỡ (K8 định nghĩa lại theo độ cao) | Chỉ tấn công bóng cao hơn lưới; không bỏ smash; còn lại dink | AoP p.46, 89, 112, 118 |
| 6 | **Độ sâu giao và trả giao** + tỉ lệ giao vào + người giao ở lại baseline đến khi có return (K1, K2) | Giao sâu, vào trước hết; trả sâu rồi lên | AoP p.31, 86–88, 93 |
| 7 | **Khoảng cách đồng đội & tách đôi** lúc đối thủ chạm bóng (K18, K19) | "Dây 10 ft"; một trên một dưới tạo khoảng trống lớn | AoP p.126–127, 75 |
| 8 | **Thời gian ở vùng chuyển tiếp** lúc đối thủ chạm bóng (K6) | No‑man's land tệ hơn ở lại cuối sân | AoP p.56, 62, 94 |

K24 (điểm khi giao/trả, diễn biến điểm) giữ làm bối cảnh, rẻ. Bỏ hoặc định nghĩa lại:
- K7 dinks/pha: số lượng vô nghĩa nếu không đi với K8 → gộp vào 5 làm bối cảnh.
- K9 reset success: không có cơ sở trong AoP, định nghĩa cần biết "đang bị tấn công" → hoãn, sau này gộp vào "cú mềm khi bị tấn công" theo MP §4.
- K13 winners: gộp vào "cú kết thúc điểm".
- K14 net clearance: một camera đo kém; đổi thành dải (quá thấp / tốt / pop‑up) thay vì phân phối liên tục.
- K15–K17 quãng đường/tốc độ: không sách nào coi là chỉ số huấn luyện → bỏ khỏi báo cáo, giữ trong CSV.
- K21 recover về giữa nửa sân: phạt chính lối chơi shadowing đúng (AoP p.126) → đổi thành trung điểm cặp + khoảng cách.
- K22/K23 pose: hoãn tới khi có camera bên; chỉ làm bên gần.
- K12 "unforced": bỏ điều kiện tốc độ bóng tới; định nghĩa đơn giản = lỗi khi cú trước của đối thủ là dink/drop/return không tấn công.

Hình thức dashboard: HLV huấn luyện bằng **video**, không bằng bảng số. Ưu tiên: (1) danh sách pha có mốc thời gian và **clip bấm được** (ffmpeg cắt theo pha), lọc theo người/loại cú/kết quả — ví dụ "mọi cú thứ 3 hỏng của A1"; (2) trang "3 điều cần sửa" mỗi trận với clip minh chứng; (3) thẻ từng VĐV 8 KPI so với trung bình trượt của chính họ; (4) minimap theo pha; (5) trends. Video gắn nhãn cả trận ít giá trị hơn clip; làm sau. Một trang PDF in được cho HLV cầm ra sân.

## 8. Quy trình builder + QC — nguyên tắc đưa vào brief

1. **Đóng băng tiêu chí theo milestone.** ACCEPTANCE của milestone chốt trước khi builder bắt đầu; cảnh/gate mới vào backlog, chỉ áp từ milestone sau, và phải được chủ dự án duyệt. QC không được thêm test "fail on commit hiện tại" giữa vòng.
2. **Một vòng = một giả thuyết = một thay đổi**, có bảng cân theo tầng trước/sau (own_loss của R16 là đúng, giữ). Thay đổi không làm bucket mục tiêu co lại thì bỏ, không "giữ vì không hại".
3. **Dữ liệu thật là trọng tài.** Mọi gate có bản đối chiếu trên video thật; không tham số nào chỉ có bằng chứng mô phỏng. Simulator phải khớp thống kê đo trên video thật (split/s, jump, recall) và được kiểm lại mỗi milestone.
4. **Ngân sách độ phức tạp trong SPEC**: ≤ 25 tham số identity (M2_identity §4 đã nói, hiện 127); thêm một tham số phải xoá một; ≤ 700 dòng cho phần identity.
5. **QC phán xử, không đồng thiết kế.** QC tái tạo số liệu, phân rã lỗi về tầng, nêu bằng chứng; không kê đơn công thức. Vòng 7–17 QC viết cả toán cho builder (STATUS F‑M2‑45…57) nên không còn ai độc lập để kiểm. Nếu cần thiết kế, tách agent "thiết kế" khỏi agent "QC".
6. **Dừng theo luật.** Ba vòng liên tiếp chỉ số chính trên dữ liệu thật không cải thiện → dừng hướng, báo chủ dự án. Không có luật này nên M2 chạy 17 vòng.
7. **Con người quyết**: phạm vi gate, trade‑off sản phẩm (bấm chọn người, sửa tay), thu dữ liệu, dừng/đổi hướng, định nghĩa KPI. Agent không được tự quyết ba thứ đó.
8. **Giữ context nhỏ.** CURRENT.md ≤ 2 trang (trạng thái, gate, 5 finding mở); STATUS lưu trữ. Builder đọc CURRENT + HANDOVER + SPEC phần liên quan, không đọc 143 KB.
9. **Vòng phản hồi nhanh**: bộ smoke ≤ 2 phút (3 cảnh + own1 từ detection đã lưu) chạy mỗi commit; bộ đầy đủ chạy đêm. Dòng PANEL trong commit giữ.
10. **Pre‑mortem trước hand‑back**: builder liệt kê các cảnh/tầng mà thay đổi có thể làm hỏng và kết quả chạy chúng. QC chỉ cần kiểm danh sách này trước.

## 9. Kế hoạch 2–4 tuần

| Tuần | Chủ dự án | QC agent | Builder (mới) | Đầu ra kiểm chứng được | Điểm dừng quyết định |
|---|---|---|---|---|---|
| 1 | Quyết chọn C. Thử điện thoại trên cột 4 m, khoá exposure; quay **3 buổi** đúng chuẩn (có 1 buổi thay người/đổi sân); đặt mua camera nếu cần. Cho HLV xem mock 1 trang của dashboard (mục 7) | Viết ACCEPTANCE v2 theo mục 3; chốt ≤ 10 cảnh regression; viết CURRENT.md; đặc tả công cụ nhãn thưa | Nhánh mới từ m2‑redesign: giữ L1, bỏ L2–L4, thêm `--roster roster.json` (4 box + đội giao trước), gán theo pha, độ tin cậy mỗi pha; xoá test của cơ chế đã bỏ | own1 với roster: phủ ≥ 0,94/0,97, 4 ID (bằng vòng 5); regression 10 cảnh xanh; players: ≤ 25 tham số | Cuối tuần: HLV có chịu bấm 4 người không? Có video chuẩn chưa? Nếu không có video → mọi việc tuần 2 lùi |
| 2 | Cùng 1 người gán nhãn 2 buổi: danh tính thưa + biên pha (≈ 5 h/buổi) | Chạy M2 v2 trên video mới, đo theo AC‑2.4 mới; kiểm sim‑vs‑real | M3a: tracker bóng 2‑D + bounce/hit trên detector hiện có; chạy own1 so GT 17 pha | Bảng M2 trên 2 buổi thật; hit/bounce recall sơ bộ trên own1 | **Merge M2** nếu đạt AC‑2.4 v2; nếu recall bóng < 70 % → quyết train TrackNet |
| 3 | Gán tâm bóng 2–3 k khung (sửa đề xuất của detector); nhãn hit/bounce 30 pha | Gate M3/M4 trên dữ liệu thật; review GT | M3b train/fine‑tune TrackNetV3 (nếu cần); M4 pha/cú/luật theo mục 0; **M7‑lite**: danh sách pha + clip + 3 KPI vị trí (1, 7, 8) | report v0 đưa cho HLV; hit F1, bounce recall trên 30 pha | HLV phản hồi: đúng thứ họ cần không? Điều chỉnh 8 KPI |
| 4 | Buổi làm việc với HLV trên report v0 | Gate M5 MVP; kiểm tra KPI bằng tay trên 10 pha | M5: 8 KPI mục 7; M7: thẻ VĐV, "3 điều cần sửa", trends.csv | report v1 trên 2 trận; trends 2 trận | Quyết camera thứ hai và phạm vi M6 |

## 10. Rủi ro lớn nhất chưa nói tới

1. **Ánh sáng trong nhà và shutter**: nếu CLB không đủ sáng cho ≤ 1/500 s, bóng là vệt mờ ở mọi fps và M3 không cứu được bằng model. Phải đo trước khi mua máy.
2. **Vòng tự chấm**: GT do agent QC làm (75 % tự khớp), gate do QC đặt, QC chấm. Không có người độc lập nào kiểm; mọi con số "đúng 96 %" đến nay là agent chấm agent.
3. **Không có HLV trong vòng lặp**: 24 KPI được định nghĩa từ sách, chưa HLV nào xác nhận sẽ dùng cái nào. Rủi ro làm xong dashboard không ai mở.
4. **Build vs buy chưa được thử**: PB Vision miễn phí/rẻ, yêu cầu đúng điều kiện camera như CAMERA_SETUP (4 góc, mép lưới dưới baseline xa). Dù vẫn tự làm (tiếng Việt, KPI riêng, nội bộ), nên chạy PB Vision trên cùng video để có **baseline** và để xem HLV phản ứng với báo cáo của họ.
5. **Chi phí agent và context**: 17 vòng/48 h, STATUS 143 KB, builder hết ngân sách giữa đường. Chất lượng quyết định giảm theo kích thước context; tốn tiền thật.
6. **Sân kề**: bóng và người sân kề vào khung (own1_gt_README: "several balls in play at once") → pha giả. Chọn sân rìa hoặc che bằng mask vùng.
7. **Luật mềm trong CLB**: tiếng hô điểm, replay, đánh lại không theo luật → ScoreEngine lệch. Cần đối soát điểm với lần giao kế tiếp (mục 0, luật 5.B.2) và cho phép HLV sửa điểm.
8. **Đồng thuận ghi hình** của hội viên và lưu trữ video; AGPL ổn vì nội bộ.
9. **Hai môi trường** (test Linux CPU, chạy Windows GPU, blocklist FP16 GTX 16) đã có tiền sử lệch; mỗi milestone phải có một lần chạy thật trên Windows.

## Câu hỏi cho chủ dự án

1. HLV có đồng ý bấm chọn 4 người và người vào thay (≈ 1 phút/buổi) và sửa tay vài pha tin cậy thấp không? Câu trả lời quyết định mục 2.
2. Sân CLB: trần/tường/cột có cho treo camera ở 3,5–5 m không? Ánh sáng loại gì, có đo được lux không? Có sân rìa để tránh sân kề không?
3. Buổi tập hay trận đấu quan trọng hơn cho HLV? Drill (chỉ 2–3 người, không tính điểm) có cần phân tích không? Điều này đổi định nghĩa "người chơi" và pha.
4. HLV muốn xem gì sau trận: con số, clip, hay cả hai? Trong 24 KPI họ đã dùng cái nào bằng mắt?
5. Khi quay có tiếng hô điểm rõ không? Ai giao trước có được ghi lại không?
6. Ngân sách thiết bị và thời gian người cho gán nhãn (ước tính 25 giờ cho 3 buổi)?
7. Đã thử PB Vision hay SwingVision trên video CLB chưa? Lý do tự làm là gì (để tôi cân phạm vi)?
8. Có cần dữ liệu từng VĐV theo tay thuận không (sách nhấn mạnh đánh vào backhand và điểm yếu, AoP p.97–98, 119)?
9. Số VĐV và tần suất buổi: bao nhiêu trận/tuần sẽ qua hệ thống? Quyết định có cần tự động hoá hoàn toàn hay bán tự động là đủ.

## Nguồn

- Tài liệu dự án: SPEC.md §3, §5.4, §5.7, §7; ACCEPTANCE.md AC‑2.1–2.4; HANDOVER_M2.md §2, §4–§6; M2_identity.md §1–§4; STATUS.md (Open findings vòng 15–17, QC log vòng 1–17, R1–R16, P2/P3); COACHING_DIGEST.md; RULES_DIGEST.md; CAMERA_SETUP.md; MANIFEST.md; own1_gt_README.md.
- Sách: The Art of Pickleball (Leach, 4th ed.) trang in như dẫn; USA Pickleball Official Rulebook 2026 (luật 3.A, 4.A–B, 5.B, 7.A–E, 8.B–F, 9.B–C, 10.A–E, 11.A, 13.A–I, 14.A, 15.C, 21.B/F, 22.E); Mark Price Pro Coaching Tips Vol. 1 (PDF tr.6, 11–12, 15, 17–18, 27); Pickleball Study Guide.
- GTA: Global Tracklet Association for MOT in Sports (2024): https://arxiv.org/abs/2411.08216
- McByte++: Training‑Free Long‑Term MOT for Sports Video Analytics (2026): https://arxiv.org/abs/2608.15688
- RacketVision benchmark (2025, ball/racket, tennis/badminton/table tennis): https://arxiv.org/abs/2511.17045
- TrackNetV4 (2024): https://arxiv.org/abs/2409.14543
- PB Vision yêu cầu camera và tag người chơi: https://pickleballunion.com/?p=11295 ; https://pbvision.featurebase.app/en/changelog/organize-smarter-review-more-clearly-and-record-from-your-wrist
- Tốc độ bóng: https://pickleballscience.org/how-fast-is-a-pickleball
