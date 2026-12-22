import json
import sys

import thuat_toan_1_chia_chunk_v2 as tt


def chay(duong_dan, so_dieu):
    with open(duong_dan, encoding="utf-8") as f:
        doc = tt.nfc(json.load(f))
    tat_ca = doc["legal_units"]
    a = next(u for u in tat_ca if u.get("article") == so_dieu and u.get("clause") is None and u.get("point") is None)
    out = []
    p = out.append

    H = f"{doc['document_type']} {doc['document_no']}, Điều {a['article']}. {a['title']}"
    noi = a["content"].strip()
    p(f"Bước 1.1: tiêu đề = {H!r}")
    p(f"Bước 1.2: token(tiêu đề + nội dung Điều) = {tt.dem_token(H + chr(10) + noi)} (giới hạn {tt.MAX_TOKEN})")
    if tt.vua(H, noi):
        p("  -> không vượt, tạo một chunk cấp article. Kết thúc.")
        return "\n".join(out)
    p("  -> vượt, chuyển sang bước 1.3")
    khoan = [u for u in tat_ca if u.get("article") == so_dieu and u.get("clause") is not None and u.get("point") is None]
    diem = [u for u in tat_ca if u.get("article") == so_dieu and u.get("point") is not None]
    p(f"Bước 1.3: có {len(khoan)} Khoản (đơn vị có sẵn trong cây đã duyệt), {len(diem)} Điểm")

    for k in khoan:
        Hk = f"{H}, Khoản {k['clause']}"
        nk = k["content"].strip()
        con = [q for q in diem if q["clause"] == k["clause"]]
        p(f"\nBước 3, Khoản {k['clause']}: {len(con)} Điểm, token(tiêu đề Khoản + nội dung) = {tt.dem_token(Hk + chr(10) + nk)}")
        if tt.vua(Hk, nk):
            p("  3.1 -> không vượt, tạo chunk cấp clause")
            continue
        if not con:
            p("  không có Điểm -> chia theo bước 4 (Tiết, Đoạn), cấp mixed")
            continue
        lead = tt.dong_truoc(nk, tt.DIEM_RE)
        n_lead = tt.dem_token(lead)
        kem = n_lead <= tt.LEAD_MAX
        p(f"  3.3a câu dẫn = {lead[:60]!r}..., token = {n_lead}")
        p(f"  3.3b " + (f"câu dẫn <= {tt.LEAD_MAX} token -> chép vào tiêu đề của mỗi Điểm" if kem
                       else f"câu dẫn > {tt.LEAD_MAX} token -> thành chunk mixed riêng"))
        for q in con:
            Hp = f"{Hk}, Điểm {q['point']}" + (f"\n{lead}" if kem else "")
            nq = q["content"].strip()
            ok = tt.vua(Hp, nq)
            p(f"  3.3d Điểm {q['point']}: token(tiêu đề + nội dung) = {tt.dem_token(Hp + chr(10) + nq)} -> "
              + ("tạo chunk cấp point" if ok else "vượt, chuyển sang bước 4"))
            if not ok:
                room = tt.ngan_sach(Hp)
                if room < tt.DOAN_CHAM_NGAT:
                    p(f"     giới hạn còn lại {room} < {tt.DOAN_CHAM_NGAT}: bỏ câu dẫn khỏi tiêu đề")
                for _, h, x in tt.chia_tiet(nq, Hp):
                    p(f"     bước 4 -> mixed, token = {tt.dem_token(h + chr(10) + x)}")
    out.append("\nTRUY VẾT NGUỒN (đơn vị trong Điều này, lấy từ file đã duyệt):")
    for u in [a] + khoan + diem:
        out.append(f"  {u['unit_id']}: trang nguồn {u.get('source_pages')}, độ tin cậy {'chắc' if u.get('is_confident') else 'CHƯA CHẮC, người duyệt cần xem'}")
    return "\n".join(out)


if __name__ == "__main__":
    print(chay(sys.argv[1], int(sys.argv[2])))
