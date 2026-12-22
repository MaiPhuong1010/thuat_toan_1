import json
import os
import re

import pytest

import thuat_toan_1_chia_chunk_v2 as tt

MAX = tt.MAX_TOKEN
CAU = "Doanh nghiệp phải nộp hồ sơ khai thuế đúng hạn theo quy định của pháp luật."
LEAD = "Người nộp thuế có các nghĩa vụ sau đây:"


def don_vi(uid, article, clause=None, point=None, title="Phạm vi", content="", pages=(1,)):
    return {
        "unit_id": uid, "article": article, "clause": clause, "point": point, "title": title,
        "content": content, "effective_from": "2026-01-01", "effective_to": None,
        "status": "active", "is_confident": True, "source_pages": list(pages),
    }


def van_ban(units, review=True):
    doc = {
        "document_id": "T1_2099", "document_no": "01/2099/QH15", "document_type": "Luật",
        "title": "Văn bản thử", "issuer": "Quốc hội", "issued_date": "2098-01-01",
        "effective_from": "2026-01-01", "effective_to": None, "status": "active",
        "amended_by": [], "replaced_by": None, "domains": ["tax_administration"],
        "legal_units": units,
    }
    if review:
        doc["review"] = {
            "approved_by": "quanly1", "approved_at": "2026-12-14T09:30:00+07:00",
            "editors": ["bientap1", "bientap2"], "pdf_sha256": "0" * 64,
            "agreement_rate": 0.9, "units_exported": len(units), "units_total": len(units),
        }
    return doc


def dieu_ngan():
    return van_ban([don_vi("T1_2099_D1", 1, title="Phạm vi",
                           content="Luật này quy định về thuế.\nÁp dụng cho mọi đối tượng.")])


def dieu_dai_khong_khoan():
    noi = "\n".join(f"Mục {i}. " + " ".join([CAU] * 6) for i in range(1, 61))
    return van_ban([don_vi("T1_2099_D2", 2, title="Nội dung dài", content=noi)])


def dieu_co_khoan_diem():
    diem_a = "a) " + " ".join([CAU] * 40)
    diem_b = "b) " + CAU
    diem_c = "c) " + " ".join([CAU] * 2)
    k1 = "\n".join([f"1. {LEAD}", diem_a, diem_b, diem_c])
    k2 = "2. " + " ".join([CAU] * 3)
    dieu = "\n".join([k1, k2])
    return van_ban([
        don_vi("T1_2099_D3", 3, title="Nghĩa vụ", content=dieu),
        don_vi("T1_2099_D3_K1", 3, clause=1, title="Nghĩa vụ", content=k1),
        don_vi("T1_2099_D3_K1_a", 3, clause=1, point="a", title="Nghĩa vụ", content=diem_a),
        don_vi("T1_2099_D3_K1_b", 3, clause=1, point="b", title="Nghĩa vụ", content=diem_b),
        don_vi("T1_2099_D3_K1_c", 3, clause=1, point="c", title="Nghĩa vụ", content=diem_c),
        don_vi("T1_2099_D3_K2", 3, clause=2, title="Nghĩa vụ", content=k2),
    ])


def van_ban_day_du():
    vb = dieu_ngan()
    for u in dieu_dai_khong_khoan()["legal_units"] + dieu_co_khoan_diem()["legal_units"]:
        vb["legal_units"].append(u)
    vb["legal_units"].append(don_vi("T1_2099_PL1", None, title="Phụ lục: Mẫu biểu",
                                    content="Mẫu số 01\n" + " ".join([CAU] * 3)))
    vb["review"]["units_exported"] = vb["review"]["units_total"] = len(vb["legal_units"])
    return vb


def lien_quan(uid_chunk, uid):
    return uid_chunk == uid or uid.startswith(uid_chunk + "_") or uid_chunk.startswith(uid + "_")


def chu_cai(s):
    return re.sub(r"[\W_]", "", s or "")


def test_chunk_khong_qua_512_token():
    for c in tt.chia_van_ban(van_ban_day_du()):
        assert tt.dem_token(c["heading"] + "\n" + c["text"]) <= MAX, c["chunk_id"]


def test_dieu_ngan_thanh_mot_chunk_cap_article():
    cs = tt.chia_van_ban(dieu_ngan())
    assert len(cs) == 1
    assert cs[0]["level"] == "article"
    assert cs[0]["unit_ids"] == ["T1_2099_D1"]
    assert cs[0]["heading"] == "Luật 01/2099/QH15, Điều 1. Phạm vi"


def test_moi_chunk_chi_thuoc_mot_dieu():
    vb = van_ban_day_du()
    arts = {u["unit_id"]: u["article"] for u in vb["legal_units"]}
    for c in tt.chia_van_ban(vb):
        articles = {arts[uid] for uid in c["unit_ids"]}
        assert len(articles) == 1, c["chunk_id"]


def test_khong_mat_chu_trong_don_vi_la():
    vb = van_ban_day_du()
    cs = tt.chia_van_ban(vb)
    cau_dan = {tt.dong_truoc(u["content"], tt.DIEM_RE) for u in vb["legal_units"]
               if u.get("clause") is not None and u.get("point") is None}
    for u in vb["legal_units"]:
        con = [c for c in cs if lien_quan(c["unit_ids"][0], u["unit_id"])]
        du = chu_cai("".join(c["text"] for c in con))
        for dong in u["content"].split("\n"):
            if dong.strip() in cau_dan:
                continue
            noi = re.sub(r"^\s*(\d+[a-z]?\.|[a-zđ]\))\s*", "", dong)
            if chu_cai(noi):
                assert chu_cai(noi) in du, (u["unit_id"], dong[:50])


def test_diem_nhan_cau_dan_khoan_trong_heading():
    cs = [c for c in tt.chia_van_ban(dieu_co_khoan_diem()) if c["level"] == "point"]
    assert {c["unit_ids"][0] for c in cs} == {"T1_2099_D3_K1_b", "T1_2099_D3_K1_c"}
    for c in cs:
        assert LEAD in c["heading"]


def test_khoan_co_diem_dai_bi_cat_theo_bước_4():
    cs = tt.chia_van_ban(dieu_co_khoan_diem())
    cat = [c for c in cs if c["unit_ids"] == ["T1_2099_D3_K1_a"]]
    assert len(cat) >= 2
    assert all(c["level"] == "mixed" for c in cat)
    assert all(c["chunk_id"].startswith("T1_2099_D3_K1_a@v1#") for c in cat)


def test_dong_truoc_cat_dung_cau_dan():
    assert tt.dong_truoc(f"1. {LEAD}\na) Điểm a.\nb) Điểm b.", tt.DIEM_RE) == f"1. {LEAD}"


def test_tiet_nho_duoc_gop_voi_tiet_sau():
    ds = [("Tiết", "H, tiết a", "x " * 10), ("Tiết", "H, tiết b", "y " * 10)]
    ra = tt.gop_tiet_nho(ds)
    assert len(ra) == 1
    assert ra[0][1] == "H, tiết a"
    assert ra[0][2].count("\n") == 1


def test_tiet_du_lon_khong_gop():
    lon = " ".join([CAU] * 20)
    ds = [("Tiết", "H, tiết a", lon), ("Tiết", "H, tiết b", lon)]
    assert len(tt.gop_tiet_nho(ds)) == 2


def test_cat_doan_khong_cat_dong_ngan():
    assert tt.cat_doan("Dòng một.\nDòng hai.", MAX) == ["Dòng một.\nDòng hai."]


def test_cat_doan_cat_cau_dai_va_giu_nguyen_chu():
    text = " ".join([CAU] * 200)
    ra = tt.cat_doan(text, 100)
    assert all(tt.dem_token(x) <= 100 for x in ra)
    assert chu_cai(" ".join(ra)) == chu_cai(text)


def test_phu_luc_co_level_mixed_va_khong_co_dieu():
    cs = [c for c in tt.chia_van_ban(van_ban_day_du()) if c["unit_ids"] == ["T1_2099_PL1"]]
    assert cs and all(c["level"] == "mixed" for c in cs)
    assert cs[0]["heading"].startswith("Luật 01/2099/QH15, Phụ lục")


def test_cac_truong_theo_hop_dong():
    for c in tt.chia_van_ban(van_ban_day_du()):
        assert c["version"] == 1 and c["supersedes"] is None and c["amended_by_unit"] is None
        assert c["algorithm"] == "structure-v1"
        assert c["document_id"] == "T1_2099" and c["document_no"] == "01/2099/QH15"
        assert c["domains"] == ["tax_administration"]
        assert c["level"] in ("article", "clause", "point", "mixed")
        assert c["source_pages"] == [1]


def test_chunk_id_theo_quy_uoc():
    for c in tt.chia_van_ban(van_ban_day_du()):
        assert c["chunk_id"].startswith(c["unit_ids"][0] + "@v1")
    ids = [c["chunk_id"] for c in tt.chia_van_ban(van_ban_day_du())]
    assert len(ids) == len(set(ids))


def test_tu_choi_van_ban_chua_duyet():
    with pytest.raises(ValueError, match="chưa có khối review"):
        tt.chia_van_ban(van_ban([don_vi("T1_2099_D1", 1, content="x")], review=False))


def test_tu_choi_khi_xuat_chua_du():
    vb = van_ban([don_vi("T1_2099_D1", 1, content="x")])
    vb["review"]["units_exported"] = 0
    with pytest.raises(ValueError, match="chưa đủ"):
        tt.chia_van_ban(vb)


@pytest.mark.skipif(not os.environ.get("KHO_VAN_BAN"), reason="chỉ chạy khi có file văn bản đã duyệt")
def test_van_ban_that():
    with open(os.environ["KHO_VAN_BAN"], encoding="utf-8") as f:
        data = tt.nfc(json.load(f))
    docs = data if isinstance(data, list) else [data]
    for doc in docs:
        cs = tt.chia_van_ban(doc)
        assert all(tt.dem_token(c["heading"] + "\n" + c["text"]) <= MAX for c in cs)
