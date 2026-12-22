# Báo cáo Thuật toán 1: chia chunk (structure-v1)

Nhóm: Phương, Long. Dự án Trợ lý AI Pháp lý Thuế – Kế toán.

File này gộp các nội dung cần để thầy xem: thuật toán làm gì, từ đâu ra kết quả, căn cứ thiết kế, bằng chứng đã có, và phần còn thiếu.

---

## 1. Thuật toán làm gì

Đầu vào là một văn bản đã duyệt (LegalDocument, tầng A). Thuật toán chia văn bản thành các chunk không quá 512 token, ghi ra file JSONL theo hợp đồng `Chunk` (tầng B).

Quy tắc chính (chi tiết trong `thuat_toan_1_ma_gia.txt`):
1. Điều không quá 512 token thì giữ nguyên thành một chunk.
2. Điều vượt 512 token thì chia theo cây đã duyệt: Khoản, rồi Điểm. Khoản không có Điểm thì chia theo Tiết, Đoạn.
3. Câu dẫn của Khoản dưới 100 token được chép vào heading của mỗi Điểm.
4. Tiết nhỏ dưới 50 token được gộp với Tiết sau, nếu tổng không quá 512.
5. Đoạn quá dài được cắt tại khoảng trắng gần nhất, hoặc đúng giới hạn.

Thuật toán không tự tách cấu trúc từ chữ. Cây Điều, Khoản, Điểm đã được người duyệt xác nhận ở tầng A.

---

## 2. Truy vết: từ kết quả về văn bản gốc

Mỗi chunk đi ngược về văn bản gốc theo chuỗi sau:

1. **Chunk** có `unit_ids` (đơn vị tạo ra chunk đó) và `source_pages` (trang nguồn của chunk).
2. **Đơn vị** (`legal_units`) có `unit_id` theo dạng `ND254_2026_D1_K2_a`. Đơn vị có `source_pages` là danh sách trang PDF của văn bản, và `is_confident` cho biết người duyệt có chắc không.
3. **Văn bản** được xác định bởi `document_no` (Nghị định 254/2026/NĐ-CP) và `document_id`.

Ví dụ với Điều 1 (từ bảng bằng chứng `bang_chung_ma_gia_dieu1.txt`):

| Đơn vị | Trang nguồn | Độ tin cậy |
|---|---|---|
| ND254_2026_D1 (Điều 1) | 1, 2 | chắc |
| ND254_2026_D1_K1 (Khoản 1) | 1 | chắc |
| ND254_2026_D1_K1_a, _b (Điểm a, b) | 1 | chắc |
| ND254_2026_D1_K2 (Khoản 2) | 1, 2 | chắc |
| ND254_2026_D1_K2_a đến _đ (Điểm a đến đ) | 2 | chắc |

Lưu ý: bảng trên lấy từ file **nháp chưa duyệt** (`du_lieu/nd254_chua_duyet.json`). Khi nhóm có file đã duyệt, phải chạy lại để có trang nguồn và độ tin cậy từ bản duyệt.

Bảng bằng chứng cho Điều 1 và Điều 6 đều có phần "TRUY VẾT NGUỒN" như trên, được sinh tự động từ file JSON.

---

## 3. Căn cứ thiết kế

Các quyết định trong thuật toán lấy từ tài liệu thiết kế của nhóm, không phải từ luật:

- **Ngưỡng 512 token** (ADR-03 trong `architecture-proposal.md`): nhóm đã so 10 cách chia trên dữ liệu của mình. Cắt theo cấu trúc trích đúng Điều ở 64%, so với 22% của cắt cố định, và dùng ít hơn 46% token. Tài liệu ghi rõ 512 được chọn vì độ chính xác truy xuất, không phải giới hạn của mô hình bge-m3 (mô hình nhận được tới 8.192 token).
- **Quy tắc chia** (mục 4.8 trong cùng tài liệu): Điều ≤ 512 giữ nguyên; vượt thì chia Khoản → Điểm → Tiết → Đoạn.
- **Chunk theo Khoản** (D8 trong `decisions.md`): backend hiện chỉ chia mỗi Khoản một chunk. Thuật toán này là bước thay thế, theo D14.
- **Định dạng bàn giao** (D14): chunk ghi vào `data/chunks/<algorithm>.jsonl`, theo contract `Chunk`.
- **Cổng kiểm tra**: chỉ văn bản có khối `review`, và đã xuất đủ đơn vị (`units_exported == units_total`), mới được chia.

Phần không thuộc căn cứ thiết kế: các con số 100, 50, 120 token là tham số của nhóm chọn cho thuật toán này. Chúng nằm trong mã giả, và bài kiểm tra đã khóa đúng các giá trị này.

---

## 4. Kết quả kiểm chứng đã có

### 4.1. Bài test tự động

`python -m pytest -v test_thuat_toan_1.py`: **16 đạt, 1 bỏ qua**.

Các bài đạt: chunk không quá 512 token; Điều ngắn thành một chunk; không chunk nào gộp hai Điều; không mất chữ; heading Điểm có câu dẫn đúng; Điểm dài được cắt có chunk_id `#n`; Tiết nhỏ được gộp; phụ lục có cấp mixed; các trường cố định đúng hợp đồng; chunk_id duy nhất; văn bản chưa duyệt bị từ chối.

Bài bỏ qua là `test_van_ban_that`. Bài này chạy trên file đã duyệt thật khi đặt biến `KHO_VAN_BAN`. Chưa có file đã duyệt nên chưa chạy.

### 4.2. Bảng đối chiếu mã giả (sinh bằng script)

| Điều | Đặc điểm | Kết quả |
|---|---|---|
| Điều 1 | 563 token, 2 Khoản, 7 Điểm | Vượt 512, chia theo Khoản. Khoản 1 (204 token) và Khoản 2 (381 token) đều thành chunk cấp clause. |
| Điều 6 | 3.212 token, 3 Khoản, 16 Điểm | Khoản 3 điểm g (670 token) phải cắt thành hai mảnh mixed (486 và 237 token). Điểm d Khoản 3 (511 token) vừa giới hạn. |

### 4.3. Độ phủ trên toàn bộ văn bản

Trên 45 Điều của Nghị định 254/2026 (nháp), kiểm tra độ phủ không tìm thấy dòng nội dung nào bị mất. Chunk lớn nhất 511 token. Có 165 chunk: 82 cấp clause, 29 cấp article, 32 cấp point, 22 cấp mixed.

**Lưu ý quan trọng**: bảng bằng chứng do script sinh ra và dùng cùng hàm với code. Nó cho thấy code khớp với chính nó, nhưng chưa chứng minh mã giả đủ rõ để người khác làm theo. Điều đó cần bài test tay ở mục 5.

---

## 5. Bài test tay của mã giả (làm một phần: Điều 1)

Mục đích: một người đọc mã giả, làm theo bằng giấy bút, và ra cùng kết quả với bảng bằng chứng.

Cách làm: xem hướng dẫn trong tin nhắn riêng. Ghi kết quả vào bảng dưới đây.

| Điều | Số bước | Người làm ghi | Bảng bằng chứng ghi | Khớp? |
|---|---|---|---|---|
| 1 | 0 | Chưa ghi | File nháp không có khối `review` | Chưa làm |
| 1 | 1.2 | Lớn hơn 512 (chưa ghi số 563) | 563, vượt | Kết luận khớp, thiếu số |
| 1 | 1.3 | 2 Khoản, 7 Điểm | 2 Khoản, 7 Điểm | Khớp |
| 1 | 2 | Chưa ghi | Điều 1 không có phần dẫn | Chưa làm |
| 1 | 3 (Khoản 1) | 204, không vượt, một chunk | 204, clause | Khớp |
| 1 | 3 (Khoản 2) | 381, không vượt, một chunk | 381, clause | Khớp |
| 1 | 7 (tên chunk) | ND254_2026_D1_K1@v1 và ND254_2026_D1_K2@v1 | 2 chunk cấp clause | Khớp |
| 6 | | Chưa làm | | |

Người làm: Trần Thị Mai Phương. Ngày: 22/12/2026. Phạm vi: Điều 1, các bước 1.2 đến 7. Số liệu token lấy từ bảng bằng chứng, không đếm lại.

---

## 6. Việc còn mở

- **Chưa có file đã duyệt thật.** Thư mục `data/processed/` của nhóm đang rỗng. Khi có, chạy `KHO_VAN_BAN=<file> python -m pytest -v test_thuat_toan_1.py`.
- **Bài test tay** (mục 5) còn thiếu: bước 0 và bước 2 của Điều 1, và toàn bộ Điều 6.
- **Quy ước chunk_id khi cắt** (`@v1#n`) là đề xuất của nhóm mình, chưa có trong hợp đồng dữ liệu.
- **Dấu ngăn trong heading**: hợp đồng ghi `, `, còn mục 4.8 ghi `>`. Cần nhóm thống nhất.
- **Heading của Điểm có câu dẫn dùng hai dòng**. Hợp đồng ghi heading một dòng. Cần nhóm thống nhất.
- **Cập nhật theo sửa đổi** (`amended_by_unit`, phiên bản từ 2 trở lên) thuộc thuật toán 2, chưa làm.
- **Các bước làm sạch trước khi duyệt** (tách phụ lục dính, sửa tiêu đề Điều bị đọc sai) thuộc khâu trước tầng A, không có trong code này.
