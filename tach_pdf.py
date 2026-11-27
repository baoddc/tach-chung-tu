"""Tach PDF scan trong chung-tu thanh tung phieu (NK/PX), ten file = So phieu.
Copyright (c) 2026 Mr.Storm and contributors
Phat hanh theo Giay phep MIT - xem file LICENSE.

Dung: tach.exe / tach.bat (hoi folder nguon/dich, co tach phieu noi bo khong)
  hoac python tach_pdf.py [ten-file.pdf ...] [--doi-chieu] [--hoi]
Bien moi truong: TACH_SRC / TACH_OUT (folder nguon/dich, mac dinh chung-tu / chung-tu-tach),
  TACH_NOIBO=1 (tach ca phieu noi bo AH-PNK: OCR moi trang, cham).
Che do nhanh can 2 anh mau mau_tieu_de_NK.png / mau_tieu_de_PX.png canh script (thieu -> tu dong OCR moi trang).
Chay lai se bo qua file da xong (ghi trong chung-tu-tach/_done.txt).
Ket qua: chung-tu-tach/NK|PX/<so phieu>.pdf ; bao cao: chung-tu-tach/bao-cao.txt (ghi dan)
"""
import os
for k in ("OMP_NUM_THREADS", "OMP_THREAD_LIMIT"):  # 1 luong/worker: may 4 nhan, 4 worker
    os.environ[k] = "1"
import re, sys, glob, numpy as np, pymupdf
from multiprocessing import Pool, cpu_count, freeze_support

TAC_GIA = "Copyright (c) 2026 Mr.Storm and contributors - MIT License"
# folder chua credentials.json / token.json (Google Drive): canh tach.exe hoac canh tach_pdf.py
APP_DIR = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))


def drive_id(link):
    """Lay ID thu muc tu link Drive (.../folders/<id>, ...?id=<id>) hoac chinh ID dan vao."""
    m = re.search(r"/folders/([\w-]{10,})", link) or re.search(r"[?&]id=([\w-]{10,})", link) \
        or re.fullmatch(r"([\w-]{25,})", link)
    return m.group(1) if m else None


assert drive_id("https://drive.google.com/drive/folders/1AbC_dEf-123456789xyz?usp=sharing") == "1AbC_dEf-123456789xyz"
assert drive_id("https://drive.google.com/drive/u/0/folders/1AbC_dEf-123456789xyz") == "1AbC_dEf-123456789xyz"
assert drive_id("") is None and drive_id("abc") is None


def hoi():
    """Hoi folder nguon/dich va tuy chon (ban exe va tach.bat dung chung)."""
    print(f"=== TACH PDF CHUNG TU (NK / PX) ===\n{TAC_GIA}\n(Co the keo-tha folder vao cua so nay roi nhan Enter.)\n")
    for _ in range(3):
        src = input("Folder nguon chua file PDF: ").strip().strip('"')
        if src and glob.glob(os.path.join(src, "*.pdf")):
            break
        print(f"  Khong thay file PDF nao trong: {src}")
    else:
        input("Nhap sai qua 3 lan - nhan Enter de thoat.")
        sys.exit(1)
    out = ""
    while not out:
        out = input("Folder dich luu ket qua: ").strip().strip('"')
    print("\nPhieu noi bo = phieu nhap kho mau rieng (so dang AH-PNK2026/9-0072), khong co trong bang ke.\n"
          "  N (mac dinh): KHONG tach phieu noi bo - chay NHANH. Trang cua phieu noi bo se di kem phieu dung truoc no.\n"
          "  y           : tach ca phieu noi bo - phai doc ky moi trang, CHAM hon khoang 3-4 lan.")
    nb = input("Co tach phieu noi bo khong? [y/N]: ").strip().lower() == "y"
    if input("Chi doi chieu lai bang ke, khong tach? [y/N]: ").strip().lower() == "y":
        sys.argv.append("--doi-chieu")
    drive = ""
    if input("Day ket qua len Google Drive khong? [y/N]: ").strip().lower() == "y":
        while not drive_id(drive):
            drive = input("Dan link thu muc Google Drive (drive.google.com/drive/folders/...): ").strip().strip('"')
    os.environ.update(TACH_SRC=src, TACH_OUT=out, TACH_NOIBO="1" if nb else "0", TACH_DRIVE=drive)  # tien trinh con ke thua
    print(f"\nNguon: {src}\nDich : {out}\n")


# chi hoi o tien trinh chinh (tien trinh con cua ban exe chay lai file nay voi tham so --multiprocessing-fork)
if __name__ == "__main__" and not any(a.startswith("--multiprocessing") for a in sys.argv):
    if getattr(sys, "frozen", False) or "--hoi" in sys.argv:
        sys.argv = [a for a in sys.argv if a != "--hoi"]
        hoi()

SRC, OUT =os.environ.get("TACH_SRC", "chung-tu"), os.environ.get("TACH_OUT", "chung-tu-tach")
# dong tieng Anh duoi tieu de (GOODS ... NOTE) la du phong khi OCR sot dong tieng Viet
HDR = {"NK": ("PHIEUNHAPKHO", "GOODSRECEIPTNOTE"), "PX": ("PHIEUXUATKHO", "GOODSISSUENOTE")}
is_hdr = lambda t, kinds=("NK", "PX"): any(m in re.sub(r"[^A-Z]", "", t.upper()) for k in kinds for m in HDR[k])
DONE, REPORT = os.path.join(OUT, "_done.txt"), os.path.join(OUT, "bao-cao.txt")
HERE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))  # ban exe: anh mau nam trong goi
# TACH_NOIBO=1: tach ca phieu noi bo (mau AH-PNK, khong co dong "GOODS ... NOTE") -> phai OCR moi trang (cham).
# Mac dinh: bo qua phieu noi bo, chi OCR trang giong anh mau tieu de (nhanh).
KY = os.environ.get("TACH_NOIBO") == "1"
BO_NOI_BO = not KY
# nguong khop anh mau 2 dong (tieu de + GOODS ... NOTE): do tren 3 file thang 1, dau phieu >= 0.69, trang khac <= 0.56
TM_THR = 0.62


def tm_best(a, tpls):
    """Cho khop tot nhat voi cac anh mau dong tieu de (nhieu ti le, bu sai khac do quet): (diem, x, y, rong, cao, mau)."""
    import cv2
    # so khop o nua do phan giai (nhe ~16 lan); toa do nhan 2 lai, sai so 1-2px khong anh huong o cat ben duoi
    g = cv2.resize(cv2.cvtColor(a, cv2.COLOR_RGB2GRAY), None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    best = (-1.0, 0, 0, 0, 0, "")
    for key, t in (tpls.items() if isinstance(tpls, dict) else enumerate(tpls)):
        for s in (0.8, 0.9, 1.0, 1.1, 1.2):
            tt = cv2.resize(t, None, fx=s / 2, fy=s / 2, interpolation=cv2.INTER_AREA)
            if tt.shape[0] < g.shape[0] and tt.shape[1] < g.shape[1]:
                _, sc, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(g, tt, cv2.TM_CCOEFF_NORMED))
                if sc > best[0]:
                    best = (float(sc), 2 * x, 2 * y, 2 * tt.shape[1], 2 * tt.shape[0], str(key))
    return best


def _bands(R, left_only=False):
    """Cat sat tung dong chu trong vung R bang dem diem den theo hang ngang (thay buoc det cham).
    left_only: chi lay cum chu dau tien ben trai moi dong (tach cum theo khoang trang ngang >= 15px)."""
    g = R.min(axis=2) < 140
    ink = g.sum(axis=1)
    rows = ink > 2
    for _ in range(3):  # dong dinh nhau (chu ky / dong dau / dia chi sat) -> o cao > 28px: tach tai hang it muc nhat
        r, s0, cut = 0, None, None
        for r, v in enumerate(list(rows) + [False]):
            if v and s0 is None:
                s0 = r
            elif not v and s0 is not None:
                if r - s0 > 28:
                    cut = s0 + 8 + int(np.argmin(ink[s0 + 8:r - 8]))
                    break
                s0 = None
        if cut is None:
            break
        rows[cut] = False
    out, s0 = [], None
    for r, v in enumerate(list(rows) + [False]):
        if v and s0 is None:
            s0 = r
        elif not v and s0 is not None:
            if r - s0 >= 5:
                cols = np.where(g[s0:r].any(axis=0))[0]
                c0, c1 = cols[0], cols[-1]
                if left_only:  # cum dau tien rong >= 40px (bo vet muc / le giay hep o mep trai)
                    cuts = np.where(np.diff(cols) >= 15)[0]
                    segs = [(cols[a], cols[b]) for a, b in zip([0, *(cuts + 1)], [*cuts, len(cols) - 1])]
                    c0, c1 = next((s for s in segs if s[1] - s[0] >= 40), (c0, c1))
                # le phai rong: chu so cuoi in nhat / sat mep hay bi bo doc lam roi (NK25/01-002 thay vi -0021)
                out.append(R[max(0, s0 - 2):r + 2, max(0, c0 - 3):c1 + 14])
            s0 = None
    return out


tm_score = lambda a, t: tm_best(a, [t])[0]


def _init():
    global _ocr, _tpl, _dc
    if "_ocr" not in globals():
        import onnxruntime as ort

        class _SO(ort.SessionOptions):  # rapidocr khong cho chinh luong; 1 luong/worker tranh tranh chap CPU
            def __init__(self):
                super().__init__()
                self.intra_op_num_threads = self.inter_op_num_threads = 1
        ort.SessionOptions = _SO
        import rapidocr_onnxruntime as ro, yaml, tempfile
        root = os.path.dirname(ro.__file__)
        cfg = yaml.safe_load(open(os.path.join(root, "config.yaml"), encoding="utf-8"))
        for sec in ("Det", "Cls", "Rec"):
            cfg[sec]["model_path"] = os.path.join(root, cfg[sec]["model_path"])
        cfg["Det"]["limit_side_len"] = 352  # mac dinh 736 phong dai anh thap len 2.5 lan -> cham
        cp = os.path.join(tempfile.gettempdir(), f"rapidocr_fast_{os.getpid()}.yaml")
        yaml.safe_dump(cfg, open(cp, "w", encoding="utf-8"))
        _ocr = ro.RapidOCR(config_path=cp)
    if "_tpl" not in globals():
        import cv2
        cv2.setNumThreads(1)  # mac dinh 4 luong/tien trinh -> 4 worker gianh CPU nhau (do: cham hon 30%)
        _tpl, _dc = {}, {}
        # anh mau tieu de canh script (NK, PX moi; PX_cu = "PHIEU XUAT KHO VAT TU" truoc 2026); khong co -> OCR moi trang
        for f in glob.glob(os.path.join(HERE, "mau_tieu_de_*.png")):
            _tpl[f] = cv2.imdecode(np.fromfile(f, np.uint8), cv2.IMREAD_GRAYSCALE)


def ocr_strip(args):
    path, i = args
    _init()
    if path not in _dc:  # moi worker mo file 1 lan thay vi moi trang
        _dc.clear()
        _dc[path] = pymupdf.open(path)
    pg = _dc[path][i]
    p = pg.get_pixmap(dpi=100)
    full = np.frombuffer(p.samples, np.uint8).reshape(p.h, p.w, p.n)[:, :, :3]

    def strip(k):  # xoay k*90 do nguoc chieu kim dong ho; shortcut: tieu de + so phieu nam o 12-50% chieu cao trang
        b = np.rot90(full, k)
        return np.ascontiguousarray(b[int(b.shape[0] * 0.12):int(b.shape[0] * 0.50)])

    a = strip(0)
    if _tpl:  # so voi moi anh mau (file PX co the chua trang "PHIEU NHAP KHO" va nguoc lai)
        m = tm_best(a, _tpl)
        if m[0] < TM_THR:  # trang scan nam ngang (mau PX truoc 2026): thu xoay trai / phai, lay huong khop nhat
            m, k = max(((tm_best(strip(k), _tpl), k) for k in (1, 3)), key=lambda z: z[0][0])
            if m[0] >= TM_THR or KY:
                a = strip(k)
    if not KY and _tpl:
        sc, x, y, tw, th, mau = m
        if sc < TM_THR:
            return ""  # khong giong dong tieu de -> khong phai trang dau phieu, bo OCR
        # bo buoc det (cham): dong tieu de o vi tri khop, cat sat cac dong quanh do roi doc 1 lan
        X0, X1 = max(0, int(x - 0.6 * tw)), min(a.shape[1], int(x + 1.6 * tw))  # rong: mau NK cu so dai hon tieu de
        # khong doc dong tieu de (o rong nhat, ~60% thoi gian doc): diem khop anh mau da du chac la trang dau phieu
        # (dau phieu >= 0.69, trang khac <= 0.56); khong ra so -> cach day du ben duoi se doc lai tieu de
        title = HDR["PX" if "PX" in os.path.basename(mau) else "NK"][0]
        if mau.endswith("PX_cu.png"):  # "So phieu: PX25/01-0023" o goc trai, hang ngay tren tieu de
            crops = _bands(a[max(0, int(y - 1.2 * th)):int(y + 0.2 * th), :max(1, x)], left_only=True)
        else:  # ngay / "So phieu (No.)" / "So: NK25/01-0008" ngay duoi tieu de (mau NK cu: bat dau cao hon)
            # chi toi het dong so phieu (~2.0*th): cac dong dai ben duoi ("Don vi giao"...) lam cham ma khong can
            crops = _bands(a[int(y + 0.9 * th):min(a.shape[0], int(y + 2.0 * th)), X0:X1])
        rec = lambda cs: " | ".join(z[0] for z in _ocr.text_recognizer([np.ascontiguousarray(c) for c in cs])[0]) if cs else ""
        t = title + " | " + rec(crops[:2])  # 2 dong dau thuong da co so; dong dai doc ton ~1s -> chi doc khi can
        if find_no(t):
            return t
        if len(crops) > 2:
            t += " | " + rec(crops[2:])
            if find_no(t):
                return t
        if find_no_loose(t):  # chu viet tay dinh vao so: loc net nhat ngay tren cac dong da cat (re)
            for T in (170, 190, 150):
                t2 = rec([np.where(c.max(axis=2, keepdims=True) < T, c, 255).astype(np.uint8) for c in crops])
                if find_no(t2):
                    return title + " | " + t2
    text = _read(a)  # khong doc duoc trong o nho (mau khac, chu viet tay...) -> cach day du
    if is_hdr(text) and not find_no(text):  # chu viet tay (nhat mau hon chu in) dinh vao so -> loc bo, thu vai nguong
        for T in (170, 190, 150):
            t2 = _read(np.where(a.max(axis=2, keepdims=True) < T, a, 255).astype(np.uint8))
            if find_no(t2):
                return t2
    return text


def _read(a):
    # rec ~0.2s/dong nen chi doc cac dong giua trang (tieu de, so phieu); khop tieu de ma chua thay so thi doc not
    boxes, _ = _ocr.text_detector(a)
    if boxes is None or len(boxes) == 0:
        return ""
    boxes = _ocr.sorted_boxes(boxes)
    crops = _ocr.get_crop_img_list(a, boxes)
    txt = lambda idx: " | ".join(r[0] for r in _ocr.text_recognizer([crops[k] for k in idx])[0])
    # tieu de + dong "So phieu (No.)" la dong ngan, nam giua trang; dong lien he/dia chi thi khong
    W = a.shape[1]
    mid = [k for k, b in enumerate(boxes)
           if 0.38 < (b[:, 0].min() + b[:, 0].max()) / 2 / W < 0.62 and (b[:, 0].max() - b[:, 0].min()) / W < 0.45][:8]
    if not mid:
        return ""
    head = txt(mid)
    if not is_hdr(head) or find_no(head):
        return head
    rest = [k for k in range(len(boxes)) if k not in mid]  # co tieu de ma chua thay so -> doc not
    return head + " | " + txt(rest) if rest else head


def find_no(txt):
    # shortcut: OCR co the doc sai chu so; bao cao se bat truong hop thieu/trung
    # mau cong ty con / truoc 2026: "So: NM26/01-0135", "So phieu: PX25/01-0023", "AH-PNK2026/9-0072".
    # uu tien so dung sau chu "So"/"So phieu" (cung hang con "Lenh xuat kho: DDC.LX124/12-1513", PO.../LN... o duoi)
    # duoi luon 4 chu so (so doc thieu -> bo, de chuyen cach doc day du); khong lay ma tham chieu DDC.PO / LN / LX
    pat = r"(?!PO|LN|LX)[A-Z]{2,3}(?:-[A-Z]{2,4})?\d{2,4}/\d{1,2}-\d{4}"
    m = (re.search(r"\bS[o06]?\s*(?:phi\w*)?\s*[:.;]\s*(" + pat + r")(?!\d)", txt, re.I)
         or re.search(r"(?<![.\w])(" + pat + r")(?!\d)", txt, re.I))
    if m:
        return m.group(1).upper().replace("/", "-")
    m = re.search(r"\(No\.?\)\s*[:;.]?\s*(\d{10})(?!\d)", txt) or re.search(r"\b((?:49|50)\d{8})\b", txt)
    return m.group(1) if m else None


def find_no_loose(txt):
    # 10 chu so dau khi con thua 1-2 ky tu (chu viet tay) -> co the sai, phai bao de kiem tra lai
    m = re.search(r"\b((?:49|50)\d{8})\d{1,2}\w?\b", txt)
    return m.group(1) if m else None


def log(msg):
    print(msg, flush=True)
    open(REPORT, "a", encoding="utf-8").write(msg + "\n")


def day_drive(out, link):
    """Day toan bo folder ket qua len thu muc Drive (giu cau truc NK/PX); file da co cung ten thi bo qua.
    Can credentials.json (OAuth client "Desktop app") canh tach.exe / tach_pdf.py; lan dau mo trinh duyet dang nhap."""
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    cred_f, tok_f = os.path.join(APP_DIR, "credentials.json"), os.path.join(APP_DIR, "token.json")
    if not os.path.exists(cred_f):
        log(f"!! Khong day len Drive: thieu file {cred_f} (xem HUONG-DAN-DRIVE.txt)")
        return
    scopes = ["https://www.googleapis.com/auth/drive"]  # can quyen ghi vao thu muc co san (drive.file khong du)
    creds = Credentials.from_authorized_user_file(tok_f, scopes) if os.path.exists(tok_f) else None
    if not (creds and creds.valid):
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            print("Mo trinh duyet de dang nhap Google va cho phep truy cap Drive...")
            creds = InstalledAppFlow.from_client_secrets_file(cred_f, scopes).run_local_server(port=0)
        open(tok_f, "w", encoding="utf-8").write(creds.to_json())
    svc = build("drive", "v3", credentials=creds)
    kw = dict(supportsAllDrives=True)

    def con(parent):  # {ten: (id, la_thu_muc)} trong 1 thu muc Drive
        res, tok = {}, None
        while True:
            r = svc.files().list(q=f"'{parent}' in parents and trashed=false", pageToken=tok, pageSize=1000,
                                 fields="nextPageToken, files(id, name, mimeType)",
                                 includeItemsFromAllDrives=True, **kw).execute()
            res.update({f["name"]: (f["id"], f["mimeType"].endswith("folder")) for f in r["files"]})
            if not (tok := r.get("nextPageToken")):
                return res

    def thu_muc(name, parent, co):
        if name in co and co[name][1]:
            return co[name][0]
        return svc.files().create(body={"name": name, "parents": [parent], "mimeType": "application/vnd.google-apps.folder"},
                                  fields="id", **kw).execute()["id"]

    goc = drive_id(link)
    dich = thu_muc(os.path.basename(os.path.abspath(out)), goc, con(goc))
    viec, bo = [], 0  # (duong dan, id thu muc Drive)
    for d, _, files in os.walk(out):
        rel = os.path.relpath(d, out)
        pid = dich
        for part in ([] if rel == "." else rel.split(os.sep)):
            pid = thu_muc(part, pid, con(pid))
        co = con(pid)
        for f in sorted(files):
            if f == "bao-cao.txt" and f in co:  # bao cao thay doi moi lan chay -> cap nhat noi dung
                svc.files().update(fileId=co[f][0], media_body=MediaFileUpload(os.path.join(d, f)), **kw).execute()
            elif f == "_done.txt" or f in co:  # da co tren Drive (chay lai) -> bo qua
                bo += f in co
            else:
                viec.append((os.path.join(d, f), pid))

    # file nho (~0.6MB) nen thoi gian nam o cho phan hoi chu khong o bang thong: day song song 8 luong,
    # file < 5MB gui 1 lan (khong mo phien resumable = bot 1 luot goi). httplib2 khong an toan da luong -> moi luong 1 ket noi
    import threading
    from concurrent.futures import ThreadPoolExecutor
    tl, khoa, xong = threading.local(), threading.Lock(), [0]

    def day(job):
        p, pid = job
        if not hasattr(tl, "svc"):
            tl.svc = build("drive", "v3", credentials=creds, cache_discovery=False)
        for lan in range(3):  # loi mang tam thoi / Google bao qua tai -> thu lai
            try:
                tl.svc.files().create(body={"name": os.path.basename(p), "parents": [pid]}, fields="id", **kw,
                                      media_body=MediaFileUpload(p, resumable=os.path.getsize(p) > 5 << 20)).execute()
                break
            except Exception:
                if lan == 2:
                    raise
                import time
                time.sleep(2 * (lan + 1))
        with khoa:
            xong[0] += 1
            print(f"  Drive: {xong[0]}/{len(viec)} file", end="\r", flush=True)

    with ThreadPoolExecutor(8) as ex:
        list(ex.map(day, viec))
    print()
    log(f"Google Drive: da day {len(viec)} file moi, bo qua {bo} file da co -> https://drive.google.com/drive/folders/{dich}")


def ket_thuc():
    log(f"--- Tao boi cong cu tach chung tu. {TAC_GIA}")
    print("XONG")
    if getattr(sys, "frozen", False):  # ban exe chay bang double-click: giu cua so de doc ket qua
        input(f"\nKet qua trong \"{OUT}\" - xem bao-cao.txt. Nhan Enter de dong...")
    sys.exit()


MARK = "=== DOI CHIEU BANG KE (trang bia) <-> PHIEU ==="


NUM = re.compile(r"\b(?:49|50)\d{8}\b")  # shortcut: OCR bang ke co the sai chu so -> co goi y "giong" khi doi chieu


def doi_chieu(kind, name, made, ke=None):
    """Doi chieu 2 chieu: so phieu tren bang ke (trang bia) va cac phieu da tach (made = ten file khong .pdf).
    ke = tap so phieu da doc tu bang ke; None -> doc lai tu file _bia_ da tach (che do --doi-chieu)."""
    global _cov
    stem = os.path.splitext(name)[0]
    if ke is None:
        bia = os.path.join(OUT, kind, f"_bia_{stem}.pdf")
        if not os.path.exists(bia):
            log(f"DOI CHIEU {name}: !! khong co trang bia (bang ke) de doi chieu")
            return
        if "_cov" not in globals():
            from rapidocr_onnxruntime import RapidOCR
            _cov = RapidOCR()
        txt = ""
        for pg in pymupdf.open(bia):
            for dpi in (100, 150):  # OCR 1 luot co the sot dong (vd NK 01 sot 5000043006) -> doc 2 do phan giai, gop lai
                p = pg.get_pixmap(dpi=dpi)
                r, _ = _cov(np.frombuffer(p.samples, np.uint8).reshape(p.h, p.w, p.n)[:, :, :3], use_cls=False)
                txt += " ".join(x[1] for x in (r or [])) + " "
        ke = set(NUM.findall(txt))
    ph = set(made)
    thieu, thua = sorted(ke - ph), sorted(ph - ke)
    near = lambda x, y: len(x) == len(y) and sum(c != d for c, d in zip(x, y)) <= 2
    log(f"DOI CHIEU {name}: bang ke {len(ke)} so | phieu {len(ph)}")
    for x in thieu:
        g = [y for y in thua if near(x, y)]
        log(f"  bang ke co, khong co phieu: {x}" + (f"  (giong phieu {g[0]} -> nghi OCR doc sai)" if g else "  !! THIEU PHIEU"))
    for y in thua:
        g = [x for x in thieu if near(x, y)]
        if not g:
            log(f"  phieu co, khong co trong bang ke: {y}" + ("  (phieu noi bo)" if y.startswith("AH-") else "  !! KIEM TRA"))
    if not thieu and not thua:
        log("  => KHOP hoan toan 2 chieu")


def submit(path, pool):
    """Gui truoc viec quet tieu de moi trang cua 1 file vao hang doi."""
    return pool.map_async(ocr_strip, [(path, i) for i in range(len(pymupdf.open(path)))], chunksize=2)


def process(path, pool, seen, fut):
    kind = os.path.basename(path)[:2].upper()
    name = os.path.basename(path)
    stem = os.path.splitext(name)[0]
    d = pymupdf.open(path)
    n = len(d)
    texts = fut.get()
    # moi trang co tieu de phieu (nhap HAY xuat, ke ca khac loai file) deu bat dau 1 phieu moi
    starts, loose = [], set()
    for i, t in enumerate(texts):
        if is_hdr(t):
            no = find_no(t)
            if no is None and (no := find_no_loose(t)):
                loose.add(i)
            starts.append((i, no))
    log(f"{name}: {n} trang, {len(starts)} phieu")
    if not starts:
        log("  !! khong tim thay phieu nao - bo qua")
        return
    if starts[0][0] > 0:  # bien ban ban giao dau file
        starts.insert(0, (0, "_bia_" + stem))
    od = os.path.join(OUT, kind)
    os.makedirs(od, exist_ok=True)
    for k, (s, no) in enumerate(starts):
        e = starts[k + 1][0] if k + 1 < len(starts) else n
        if no is None:
            no = f"_KHONG_DOC_DUOC_{stem}_tr{s + 1}"
            # ghi them so OCR doc duoc mot phan + so phieu truoc/sau de de tim va doi ten tay
            doan = ", ".join(re.findall(r"\d{6,}", texts[s])) or "khong co"
            truoc = next((x for _, x in reversed(starts[:k]) if x and not x.startswith("_")), "-")
            sau = next((x for _, x in starts[k + 1:] if x), "-")
            log(f"  !! trang {s + 1}-{e}: khong doc duoc so phieu -> {no} | so doc duoc mot phan: {doan}"
                f" | phieu truoc: {truoc} | phieu sau: {sau}")
        if s in loose:
            log(f"  !! trang {s + 1}: so phieu {no} doc chua chac (chu viet tay?) - kiem tra lai bang mat")
        if BO_NOI_BO and no.startswith("AH-"):
            log(f"  (bo qua phieu noi bo {no}: trang {s + 1}-{e})")
            continue
        fn = f"{no}.pdf"
        if (kind, fn) in seen:
            fn = f"{no}_{stem.replace(' ', '')}_tr{s + 1}.pdf"
            log(f"  !! trung ten {no} (trang {s + 1} cua {name}) -> {fn}")
        seen.add((kind, fn))
        nd = pymupdf.open()
        nd.insert_pdf(d, from_page=s, to_page=e - 1)
        nd.save(os.path.join(od, fn), garbage=3, deflate=True)
        nd.close()
        open(DONE, "a", encoding="utf-8").write(f"{kind}\t{fn}\t{name}\n")
    open(DONE, "a", encoding="utf-8").write(f"FILE\t{name}\n")


if __name__ == "__main__":
    freeze_support()  # ban exe: tien trinh con cua Pool dung o day (sau khi cac ham da dinh nghia)
    if "--doi-chieu" in sys.argv:  # doi chieu lai cac file da tach (khong OCR lai phieu); thay phan cuoi bao-cao.txt
        if not os.path.exists(DONE):
            sys.exit(f"Chua co ket qua tach trong {OUT} - hay chay tach truoc.")
        keep = []
        for ln in (open(REPORT, encoding="utf-8-sig").read().splitlines() if os.path.exists(REPORT) else []):
            if ln == MARK or ln.startswith("Doi chieu voi trang bia"):
                break
            keep.append(ln)
        open(REPORT, "w", encoding="utf-8").write("\n".join(keep) + f"\n\n{MARK}\n")
        src = {}
        for ln in open(DONE, encoding="utf-8-sig").read().splitlines():
            p = ln.split("\t")
            if len(p) == 3:
                src.setdefault(p[2], []).append((p[0], p[1][:-4]))
        for name, items in src.items():
            doi_chieu(items[0][0], name, [fn for _, fn in items if not fn.startswith("_")])
        ket_thuc()
    files =[os.path.join(SRC, f) for f in sys.argv[1:]] or sorted(glob.glob(os.path.join(SRC, "*.pdf")))
    os.makedirs(OUT, exist_ok=True)
    seen, done = set(), set()
    if os.path.exists(DONE):
        for ln in open(DONE, encoding="utf-8-sig").read().splitlines():
            p = ln.split("\t")
            if p[0] == "FILE":
                done.add(p[1])
            elif len(p) == 3:
                seen.add((p[0], p[1]))
    for f in files:  # chi tach file ten bat dau NK / PX
        if os.path.basename(f)[:2].upper() not in HDR and os.path.basename(f) not in done:
            log(f"{os.path.basename(f)}: !! khong phai file NK/PX - bo qua")
            done.add(os.path.basename(f))
    todo = [f for f in files if os.path.basename(f) not in done]
    print(f"{len(todo)}/{len(files)} file can xu ly", flush=True)
    # mac dinh = so nhan that (~ nua so luong): do tren i3 2 nhan/4 luong: 2 tien trinh 21s, 4 tien trinh 24s, 1 tien trinh 28s
    with Pool(int(os.environ.get("TACH_WORKERS", max(1, cpu_count() // 2)))) as pool:
        futs = {}
        for j, f in enumerate(todo):
            for g in todo[j:j + 3]:  # nap truoc viec cua 2 file ke tiep -> 4 tien trinh khong phai ngoi cho
                if g not in futs:
                    futs[g] = submit(g, pool)
            process(f, pool, seen, futs.pop(f))
    if os.environ.get("TACH_DRIVE"):
        print("\nDang day ket qua len Google Drive...", flush=True)
        try:
            day_drive(OUT, os.environ["TACH_DRIVE"])
        except Exception as e:  # loi mang / quyen: ket qua tach van con nguyen tren may, chay lai se day tiep
            log(f"!! Day len Drive loi: {e} - ket qua van o {OUT}, chay lai de day tiep (file da co se bo qua)")
    ket_thuc()
