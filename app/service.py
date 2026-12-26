import hashlib, math, os, re, sqlite3, uuid
from datetime import date
from pathlib import Path
from app import config

DB = os.getenv("LABFLOW_DB", "labflow.db")
FAULT = {"katalog": False}

def q(sql, args=()):
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    try:
        with con:
            return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()

def reset():
    for t in ("anggota", "alat", "pinjam", "jadwal", "antrean", "chat"):
        q(f"DROP TABLE IF EXISTS {t}")
    q("CREATE TABLE anggota(nim TEXT PRIMARY KEY, nama TEXT, denda INT)")
    q("CREATE TABLE alat(id TEXT PRIMARY KEY, nama TEXT, kategori TEXT, stok INT, harga INT)")
    q("CREATE TABLE pinjam(id TEXT, key TEXT UNIQUE, nim TEXT, alat_id TEXT, hari INT, tanggal TEXT)")
    q("CREATE TABLE jadwal(lab TEXT, tanggal TEXT, mulai INT, selesai INT, nim TEXT)")
    q("CREATE TABLE antrean(id TEXT, nim TEXT, alat_id TEXT, hari INT, alasan TEXT, status TEXT)")
    q("CREATE TABLE chat(nim TEXT, role TEXT, content TEXT)")
    for a in [("2301001", "Andi", 0), ("2301002", "Sinta", 10000)]:
        q("INSERT INTO anggota VALUES(?,?,?)", a)
    for a in [("AL-01", "Arduino Uno", "mikrokontroler", 5, 250000),
              ("AL-02", "Raspberry Pi 5", "mikrokontroler", 0, 1500000),
              ("AL-03", "Kamera DSLR", "multimedia", 1, 8000000),
              ("AL-04", "Multimeter", "elektronika", 4, 200000)]:
        q("INSERT INTO alat VALUES(?,?,?,?,?)", a)

def cari_alat(kata=""):
    if FAULT["katalog"]:
        raise ConnectionError("API katalog 503")
    k = f"%{kata}%"
    return q("SELECT * FROM alat WHERE nama LIKE ? OR kategori LIKE ?", (k, k))

def pinjaman_saya(nim):
    return q("SELECT id, alat_id, hari, tanggal FROM pinjam WHERE nim=?", (nim,))

def perlu_persetujuan(denda, harga, hari):
    alasan = []
    if denda > 0: alasan.append("anggota punya denda")
    if harga > config.MAX_HARGA_OTOMATIS: alasan.append("alat bernilai tinggi")
    if hari > config.MAX_HARI: alasan.append(f"lebih dari {config.MAX_HARI} hari")
    return ", ".join(alasan)

def pinjam_alat(nim, alat_id, hari, disetujui=False):
    key = hashlib.sha256(f"{nim}|{alat_id}|{date.today()}".encode()).hexdigest()
    lama = q("SELECT id FROM pinjam WHERE key=?", (key,))
    if lama:
        return {"tiket": lama[0]["id"], "idempotent_replay": True}
    orang = q("SELECT * FROM anggota WHERE nim=?", (nim,))
    alat = q("SELECT * FROM alat WHERE id=?", (alat_id,))
    if not orang or not alat:
        return {"error": "anggota atau alat tidak ditemukan"}
    a = alat[0]
    if a["stok"] < 1:
        lain = q("SELECT id,nama FROM alat WHERE kategori=? AND stok>0", (a["kategori"],))
        return {"error": "stok habis", "alternatif": lain}
    alasan = perlu_persetujuan(orang[0]["denda"], a["harga"], hari)
    if alasan and not disetujui:
        ada = q("SELECT id FROM antrean WHERE nim=? AND alat_id=? AND status='PENDING'", (nim, alat_id))
        aid = ada[0]["id"] if ada else "AP-" + uuid.uuid4().hex[:6].upper()
        if not ada:
            q("INSERT INTO antrean VALUES(?,?,?,?,?,'PENDING')", (aid, nim, alat_id, hari, alasan))
        return {"approval_id": aid, "alasan": alasan}
    tid = "PJ-" + uuid.uuid4().hex[:6].upper()
    q("INSERT INTO pinjam VALUES(?,?,?,?,?,?)", (tid, key, nim, alat_id, hari, str(date.today())))
    q("UPDATE alat SET stok=stok-1 WHERE id=?", (alat_id,))
    Path("tiket").mkdir(exist_ok=True)
    Path(f"tiket/{tid}.txt").write_text(
        f"TIKET {tid}\nNIM: {nim}\nAlat: {a['nama']}\nLama: {hari} hari\n", encoding="utf-8")
    return {"tiket": tid, "file": f"tiket/{tid}.txt"}

def putuskan(aid, setuju):
    r = q("SELECT * FROM antrean WHERE id=? AND status='PENDING'", (aid,))
    if not r:
        return {"error": "antrean tidak ditemukan"}
    hasil = pinjam_alat(r[0]["nim"], r[0]["alat_id"], r[0]["hari"], True) if setuju else {}
    status = "DITOLAK" if not setuju else ("GAGAL" if "error" in hasil else "DISETUJUI")
    q("UPDATE antrean SET status=? WHERE id=?", (status, aid))
    return {"status": status, **hasil}

def booking_lab(nim, lab, tanggal, mulai, selesai):
    if selesai <= mulai:
        return {"error": "jam selesai harus setelah jam mulai"}
    b = q("SELECT * FROM jadwal WHERE lab=? AND tanggal=? AND mulai<? AND selesai>?",
          (lab, tanggal, selesai, mulai))
    if b:
        if b[0]["nim"] == nim and (b[0]["mulai"], b[0]["selesai"]) == (mulai, selesai):
            return {"status": "sudah tercatat", "idempotent_replay": True}
        return {"error": "bentrok", "terpakai": [(x["mulai"], x["selesai"]) for x in b]}
    q("INSERT INTO jadwal VALUES(?,?,?,?,?)", (lab, tanggal, mulai, selesai, nim))
    return {"status": "berhasil", "lab": lab, "tanggal": tanggal, "jam": [mulai, selesai]}

def cari_aturan(pesan, k=3):
    docs = [p for p in Path("policy/aturan.md").read_text(encoding="utf-8").split("\n\n") if p.strip()]
    tok = [re.findall(r"\w+", d.lower()) for d in docs]
    avg = sum(map(len, tok)) / len(tok)
    def skor(t):
        s = 0
        for w in set(re.findall(r"\w+", pesan.lower())):
            n, f = sum(w in x for x in tok), t.count(w)
            idf = math.log(1 + (len(tok) - n + .5) / (n + .5))
            s += idf * f * 2.5 / (f + 1.5 * (.25 + .75 * len(t) / avg))
        return s
    urut = sorted(range(len(docs)), key=lambda i: -skor(tok[i]))
    return "\n".join(docs[i] for i in urut[:k])
