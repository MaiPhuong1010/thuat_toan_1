# Thuật toán 1: chia chunk (structure-v1)

Nhóm Phương và Long, dự án Trợ lý AI Pháp lý Thuế – Kế toán.

Thuật toán nhận một văn bản **đã được duyệt** (LegalDocument, xuất từ web app thẩm định) và chia thành các chunk không quá 512 token, ghi theo hợp đồng `Chunk` của tầng B.

## 1. Vị trí trong quy trình

Theo `docs/approved-data-format.md` và `docs/decisions.md` (D14):
- Tầng A: `data/processed/<document_id>.json`, do `review_app` xuất. Đây là đầu vào.
- Tầng B: `data/chunks/structure-v1.jsonl`, do thuật toán này ghi. Đây là đầu ra.

Thư mục `data/` không đưa lên git. Thuật toán này nằm trong thư mục riêng của nhóm và không sửa các phần của nhóm khác.

## 2. Đầu vào

Một file JSON là một LegalDocument. Các trường dùng:
- `document_id`, `document_no`, `document_type`, `domains`.
- `legal_units`: danh sách Điều, Khoản, Điểm đã tách sẵn. Mỗi đơn vị có `unit_id`, `article`, `clause`, `point`, `title`, `content`, `effective_from`, `effective_to`, `status`, `source_pages`.
- `review`: khối phê duyệt. **Bắt buộc.** Gồm người duyệt, thời điểm, người chỉnh sửa, tỉ lệ đồng thuận, `units_exported`, `units_total`.

Cổng kiểm tra: văn bản không có `review`, hoặc có `units_exported != units_total`, bị từ chối. Đây là quy định của tài liệu nhóm.

## 3. Đầu ra

Mỗi dòng của file JSONL là một chunk với các trường:

| Trường | Giá trị |
|---|---|
| `chunk_id` | `<unit_id>@v1`. Nếu một đơn vị bị cắt nhiều chunk: `<unit_id>@v1#1`, `#2`, ... |
| `version`, `supersedes` | `1`, `null` |
| `document_id`, `document_no`, `document_type` | Lấy từ văn bản |
| `unit_ids` | Đơn vị tạo ra chunk |
| `level` | `article`, `clause`, `point`, hoặc `mixed` (chunk cắt ra từ đơn vị lớn hơn, phụ lục, tiết, đoạn) |
| `heading` | Ví dụ `Nghị định 254/2026/NĐ-CP, Điều 1. Phạm vi điều chỉnh, Khoản 1`. Với Điểm có câu dẫn ngắn, câu dẫn của Khoản nằm ở dòng thứ hai |
| `text` | Nội dung nguyên văn |
| `domains`, `effective_from`, `effective_to`, `status`, `source_pages` | Lấy từ văn bản và đơn vị |
| `amended_by_unit` | `null` (chunk do cập nhật theo sửa đổi sẽ điền sau) |
| `algorithm` | `structure-v1` |

## 4. Quy tắc

Mã giả đầy đủ: `thuat_toan_1_ma_gia.txt`. Tóm tắt:
1. Điều không quá 512 token thì là một chunk cấp `article`.
2. Nếu không, chia theo cây đã có sẵn: Khoản, rồi Điểm. Khoản không có Điểm thì chia theo Tiết, Đoạn.
3. Câu dẫn của Khoản dưới 100 token được chép vào heading của mỗi Điểm.
4. Điểm vượt 512 token thì chia theo Tiết, Đoạn. Tiết nhỏ dưới 50 token được gộp với Tiết sau.
5. Cắt đoạn quá dài tại khoảng trắng gần nhất nằm trong nửa sau, hoặc đúng tại giới hạn.

Khác với bản trước: thuật toán không còn tự tách Khoản, Điểm từ chữ. Cây đơn vị đã được người duyệt xác nhận ở tầng A, nên thuật toán dùng trực tiếp cây đó.

## 5. Kiểm chứng

### 5.1. Chạy bộ kiểm tra

```
pip install sentencepiece pytest
python -m pytest -v test_thuat_toan_1.py
```

Cần file tokenizer bge-m3. Mặc định code tìm tại `/root/bge_tok/sentencepiece.bpe.model`. Có thể đặt đường dẫn khác bằng biến môi trường `BGE_TOKENIZER`.

Chạy trên file đã duyệt thật:

```
KHO_VAN_BAN=data/processed/<document_id>.json python -m pytest -v test_thuat_toan_1.py
```

### 5.2. Chạy thuật toán

```
python thuat_toan_1_chia_chunk_v2.py data/processed/<document_id>.json data/chunks/structure-v1.jsonl
```

### 5.3. Bảng bài kiểm tra

| Bài kiểm tra | Chứng minh điều gì |
|---|---|
| `test_chunk_khong_qua_512_token` | Mọi chunk có heading + text không quá 512 token |
| `test_dieu_ngan_thanh_mot_chunk_cap_article` | Điều ngắn là một chunk cấp article, heading đúng định dạng |
| `test_moi_chunk_chi_thuoc_mot_dieu` | Không chunk nào gộp hai Điều |
| `test_khong_mat_chu_trong_don_vi_la` | Mọi dòng nội dung của mỗi đơn vị nằm trong chunk liên quan (đơn vị đó, cha hoặc con) |
| `test_diem_nhan_cau_dan_khoan_trong_heading` | Điểm ngắn có câu dẫn của Khoản trong heading |
| `test_khoan_co_diem_dai_bi_cat_theo_bước_4` | Điểm dài được cắt, chunk cắt ra có cấp mixed và chunk_id `#n` |
| `test_dong_truoc_cat_dung_cau_dan` | Lấy đúng câu dẫn trước Điểm đầu tiên |
| `test_tiet_nho_duoc_gop_voi_tiet_sau` | Tiết nhỏ được gộp |
| `test_tiet_du_lon_khong_gop` | Hai Tiết đều lớn thì không gộp |
| `test_cat_doan_khong_cat_dong_ngan` | Dòng ngắn không bị tách |
| `test_cat_doan_cat_cau_dai_va_giu_nguyen_chu` | Đoạn dài được cắt, không mất chữ, mỗi mảnh không quá giới hạn |
| `test_phu_luc_co_level_mixed_va_khong_co_dieu` | Phụ lục có cấp mixed, heading đúng |
| `test_cac_truong_theo_hop_dong` | Các trường cố định đúng hợp đồng |
| `test_chunk_id_theo_quy_uoc` | chunk_id đúng quy ước và duy nhất |
| `test_tu_choi_van_ban_chua_duyet` | Văn bản không có `review` bị từ chối |
| `test_tu_choi_khi_xuat_chua_du` | Văn bản xuất chưa đủ đơn vị bị từ chối |
| `test_van_ban_that` | Trên file đã duyệt thật: không chunk vượt 512 token. Chỉ chạy khi có `KHO_VAN_BAN` |

### 5.4. Kết quả gần nhất

- Bộ tổng hợp: **16 đạt, 1 bỏ qua** (bài trên file thật, vì chưa có file đã duyệt).

### 5.5. Thử nghiệm trên Nghị định 254/2026 (dữ liệu chưa duyệt)

Thử nghiệm này gọi trực tiếp hàm chia, bỏ qua cổng kiểm tra. Chỉ để xem thuật toán chạy trên dữ liệu thật. Kết quả **không** phải kết quả chính thức.

| Chỉ số | Giá trị |
|---|---|
| Số Điều | 45 Điều và 1 phụ lục |
| Số chunk | 165 |
| Chunk lớn nhất | 511 token |
| Phân bố cấp | clause 82, article 29, point 32, mixed 22 |
| Dòng nội dung không tìm thấy trong chunk | 0 |

### 5.6. Đối chiếu mã giả với ví dụ thật

`chay_mau_ma_gia.py` đi qua từng bước của mã giả cho một Điều và in từng quyết định. Hai ví dụ trên ND254 (chưa duyệt):
- `bang_chung_ma_gia_dieu1.txt`: Điều 1 (563 token, 2 Khoản). Vượt 512, chia theo Khoản, mỗi Khoản vừa.
- `bang_chung_ma_gia_dieu6.txt`: Điều 6 (3.212 token, 3 Khoản, 16 Điểm). Có Điểm chép câu dẫn, có Điểm vừa, và Điểm g của Khoản 3 phải cắt theo bước 4.

Script dùng chung hàm với code, nên đây là đối chiếu nội bộ. Đối chiếu độc lập: một người đi qua mã giả bằng tay trên cùng ví dụ, rồi so kết quả.

## 6. Những điểm chưa xong

- **Chưa có file đã duyệt thật** để chạy kiểm tra cuối cùng. Cần file `_approved.json` từ nhóm Thành, Duy, Dũng.
- **Quy ước chunk_id khi cắt nhiều chunk** (`#n`) là đề xuất của nhóm chị, chưa có trong hợp đồng dữ liệu. Cần nhóm thống nhất.
- **Heading có dòng thứ hai** khi chép câu dẫn. Hợp đồng ghi heading là một dòng ngữ cảnh. Cần thống nhất.
- **Chưa xử lý cập nhật theo sửa đổi** (`amended_by_unit`, phiên bản 2 trở lên). Thuộc thuật toán 2.
- **Chưa xử lý thay thế toàn bộ văn bản** (ví dụ Nghị định 254/2026 thay thế 123/2020 và 70/2025). Thuộc thuật toán 2.
- **Các bước làm sạch trước khi duyệt** (tách phụ lục dính, sửa tiêu đề Điều bị đọc sai) thuộc khâu trước tầng A, không có trong code này.
