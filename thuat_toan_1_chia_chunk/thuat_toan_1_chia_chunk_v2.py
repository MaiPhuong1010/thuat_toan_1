import collections
import json
import os
import re
import sys
import unicodedata

import sentencepiece as spm

MAX_TOKEN = 512
LEAD_MAX = 100
TIET_NHO = 50
DOAN_CHAM_NGAT = 120
ALGORITHM = "structure-v1"

TOKENIZER_PATH = os.environ.get("BGE_TOKENIZER", "/root/bge_tok/sentencepiece.bpe.model")
_sp = spm.SentencePieceProcessor(model_file=TOKENIZER_PATH)
_dem_cache = {}


def dem_token(s):
    if not s:
        return 0
    if s not in _dem_cache:
        _dem_cache[s] = len(_sp.encode(s))
    return _dem_cache[s]


def nfc(obj):
    if isinstance(obj, str):
        return unicodedata.normalize("NFC", obj)
    if isinstance(obj, list):
        return [nfc(x) for x in obj]
    if isinstance(obj, dict):
        return {k: nfc(v) for k, v in obj.items()}
    return obj


KHOAN_RE = re.compile(r"^\s*\d{1,2}[a-z]?\.\s+(?=\S)")
DIEM_RE = re.compile(r"^\s*[a-zđ]\)\s+(?=\S)")
CAU_RE = re.compile(r"(?<=[\.;:])\s+(?=[A-ZĐÀ-Ỹ0-9“\-–+•a-zđ]\)?)")
TIET_RE = re.compile(
    r"(?<![\d\.\w])(?P<so>\d+\.\d+(?:\.\d+)*\.?)\s+(?=[A-ZĐÀ-Ỹ])"
    r"|(?<![\w])(?P<la>[IVX]{1,5}\.)\s+(?=[A-ZĐ])"
    r"|(?<![\w])(?P<e1>[a-zđ]\d{1,2}\))\s"
    r"|(?P<mau>Mẫu số\s*:?\s*[0-9][0-9A-Za-z/\-\.]*)"
    r"|(?P<ct>[A-ZĐÀ-Ỹ][^\.\n()“”]{3,90}\(Mã số \d{2,3}\))"
    r"|(?P<dq>(?<=[“\n])Điều\s+\d+[a-z]?\.\s)"
)
NHAN_TIET = {
    "so": lambda x: f"mục {x.rstrip('.')}",
    "la": lambda x: f"phần {x.rstrip('.')}",
    "e1": lambda x: f"tiết {x}",
    "mau": lambda x: x,
    "ct": lambda x: "chỉ tiêu " + x[-14:],
    "dq": lambda x: x.rstrip(". "),
}


def vua(heading, text):
    return dem_token(heading + "\n" + text) <= MAX_TOKEN


def ngan_sach(heading):
    return MAX_TOKEN - dem_token(heading) - 2


def dong_truoc(noi, regex):
    ra = []
    for dong in noi.split("\n"):
        if regex.match(dong):
            break
        ra.append(dong)
    return "\n".join(ra).strip()


def cat_cau_dai(cau, budget):
    ra, con = [], cau
    while con:
        if dem_token(con) <= budget:
            ra.append(con)
            break
        lo, hi = 1, len(con)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if dem_token(con[:mid]) <= budget:
                lo = mid
            else:
                hi = mid - 1
        cut = con.rfind(" ", 0, lo)
        cut = cut if cut > lo // 2 else lo
        ra.append(con[:cut].strip())
        con = con[cut:].strip()
    return ra


def gop_manh(manh, budget):
    ra, cur = [], ""
    for x in manh:
        thu = cur + "\n" + x if cur else x
        if dem_token(thu) <= budget:
            cur = thu
        else:
            if cur:
                ra.append(cur)
            cur = x
    if cur:
        ra.append(cur)
    return ra


def cat_doan(text, budget):
    manh = []
    for dong in (x.strip() for x in text.split("\n") if x.strip()):
        if dem_token(dong) <= budget:
            manh.append(dong)
            continue
        for cau in CAU_RE.split(dong):
            if dem_token(cau) <= budget:
                manh.append(cau)
            else:
                manh.extend(cat_cau_dai(cau, budget))
    return gop_manh(manh, budget)


def gop_tiet_nho(ds):
    ra = []
    for cap, h, noi in ds:
        if (
            ra
            and ra[-1][0] == cap == "Tiết"
            and dem_token(ra[-1][2]) < TIET_NHO
            and dem_token(ra[-1][1] + "\n" + ra[-1][2] + "\n" + noi) <= MAX_TOKEN
        ):
            ra[-1] = ("Tiết", ra[-1][1], ra[-1][2] + "\n" + noi)
        else:
            ra.append((cap, h, noi))
    return ra


def chia_tiet(text, H):
    ms = list(TIET_RE.finditer(text))
    if len(ms) < 2:
        return [("Đoạn", H, x) for x in cat_doan(text, ngan_sach(H))]
    ranh = [0] + [m.start() for m in ms] + [len(text)]
    nhan = [None] + [NHAN_TIET[m.lastgroup](m.group(m.lastgroup).strip()) for m in ms]
    ds = []
    for i in range(len(ranh) - 1):
        doan = text[ranh[i]:ranh[i + 1]].strip()
        if not doan:
            continue
        h = H + (f", {nhan[i]}" if nhan[i] else "")
        if vua(h, doan):
            ds.append(("Tiết", h, doan))
        else:
            ds += [("Đoạn", h, x) for x in cat_doan(doan, ngan_sach(h))]
    return gop_tiet_nho(ds)


def them(ds, don_vi, level, heading, text):
    if text.strip():
        ds.append((don_vi, level, heading, text.strip()))


def chia_khoan(k, diem, H):
    Hk = f"{H}, Khoản {k['clause']}"
    noi = k["content"].strip()
    ds = []
    if vua(Hk, noi):
        them(ds, [k], "clause", Hk, noi)
        return ds
    con = [p for p in diem if p["clause"] == k["clause"]]
    if not con:
        for _, h, x in chia_tiet(noi, Hk):
            them(ds, [k], "mixed", h, x)
        return ds
    lead = dong_truoc(noi, DIEM_RE)
    kem_lead = bool(lead) and dem_token(lead) <= LEAD_MAX
    if lead and not kem_lead:
        for x in cat_doan(lead, ngan_sach(Hk)):
            them(ds, [k], "mixed", Hk, x)
    for p in con:
        Hp = f"{Hk}, Điểm {p['point']}"
        if kem_lead:
            Hp = f"{Hp}\n{lead}"
        noi_p = p["content"].strip()
        if vua(Hp, noi_p):
            them(ds, [p], "point", Hp, noi_p)
            continue
        if ngan_sach(Hp) < DOAN_CHAM_NGAT:
            Hp = f"{Hk}, Điểm {p['point']}"
        for _, h, x in chia_tiet(noi_p, Hp):
            them(ds, [p], "mixed", h, x)
    return ds


def chia_dieu(doc, a, tat_ca):
    H = f"{doc['document_type']} {doc['document_no']}, Điều {a['article']}. {a['title']}"
    noi = a["content"].strip()
    ds = []
    if vua(H, noi):
        them(ds, [a], "article", H, noi)
        return ds
    khoan = [u for u in tat_ca if u.get("article") == a["article"] and u.get("clause") is not None and u.get("point") is None]
    diem = [u for u in tat_ca if u.get("article") == a["article"] and u.get("point") is not None]
    if not khoan:
        for _, h, x in chia_tiet(noi, H):
            them(ds, [a], "mixed", h, x)
        return ds
    dan = dong_truoc(noi, KHOAN_RE)
    if dan:
        for x in cat_doan(dan, ngan_sach(H)):
            them(ds, [a], "mixed", H, x)
    for k in khoan:
        ds += chia_khoan(k, diem, H)
    return ds


def chia_phu_luc(doc, u):
    H = f"{doc['document_type']} {doc['document_no']}, {u['title']}"
    noi = u["content"].strip()
    ds = []
    if vua(H, noi):
        them(ds, [u], "mixed", H, noi)
        return ds
    for _, h, x in chia_tiet(noi, H):
        them(ds, [u], "mixed", h, x)
    return ds


def xuat_ban_ghi(doc, ds):
    tong = collections.Counter(dv[0]["unit_id"] for dv, _, _, _ in ds)
    thu = collections.Counter()
    ra = []
    for don_vi, level, heading, text in ds:
        uid = don_vi[0]["unit_id"]
        thu[uid] += 1
        cid = f"{uid}@v1" if tong[uid] == 1 else f"{uid}@v1#{thu[uid]}"
        dau = don_vi[0]
        ra.append({
            "chunk_id": cid,
            "version": 1,
            "supersedes": None,
            "document_id": doc["document_id"],
            "document_no": doc["document_no"],
            "document_type": doc["document_type"],
            "unit_ids": [u["unit_id"] for u in don_vi],
            "level": level,
            "heading": heading,
            "text": text,
            "domains": doc.get("domains", []),
            "effective_from": dau.get("effective_from"),
            "effective_to": dau.get("effective_to"),
            "status": dau.get("status"),
            "source_pages": sorted({p for u in don_vi for p in u.get("source_pages", [])}),
            "amended_by_unit": None,
            "algorithm": ALGORITHM,
        })
    return ra


def kiem_tra_duyet(doc):
    r = doc.get("review")
    if not r:
        raise ValueError(f"{doc.get('document_id')}: chưa có khối review, văn bản chưa được duyệt")
    if r.get("units_exported") != r.get("units_total"):
        raise ValueError(
            f"{doc.get('document_id')}: xuất {r.get('units_exported')}/{r.get('units_total')} đơn vị, chưa đủ"
        )


def chia_van_ban(doc):
    kiem_tra_duyet(doc)
    tat_ca = doc["legal_units"]
    ds = []
    for u in tat_ca:
        if u.get("article") is None:
            ds += chia_phu_luc(doc, u)
        elif u.get("clause") is None and u.get("point") is None:
            ds += chia_dieu(doc, u, tat_ca)
    return xuat_ban_ghi(doc, ds)


def main(argv):
    if len(argv) != 3:
        print("cách dùng: python thuat_toan_1_chia_chunk_v2.py van_ban_da_duyet.json kho_chunk.jsonl")
        return 2
    with open(argv[1], encoding="utf-8") as f:
        data = nfc(json.load(f))
    docs = data if isinstance(data, list) else [data]
    n = 0
    with open(argv[2], "w", encoding="utf-8") as f:
        for doc in docs:
            for r in chia_van_ban(doc):
                n += 1
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"văn bản: {len(docs)}, chunk: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
