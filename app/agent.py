import json, os, time
from datetime import date
from typing import Literal, TypedDict
from dotenv import load_dotenv
from langgraph.graph import StateGraph, END
from openai import OpenAI
from pydantic import BaseModel, Field
from app import config, service as s

load_dotenv()

class CariAlat(BaseModel):
    kata: str = Field("", max_length=50, description="Nama atau kategori alat")
class Kosong(BaseModel):
    pass
class PinjamAlat(BaseModel):
    alat_id: str = Field(pattern=r"^AL-\d{2}$", description="Kode alat, contoh AL-01")
    hari: int = Field(ge=1, le=14, description="Lama pinjam dalam hari")
class BookingLab(BaseModel):
    lab: Literal["LAB-A", "LAB-B"]
    tanggal: date = Field(description="YYYY-MM-DD")
    mulai: int = Field(ge=8, le=16)
    selesai: int = Field(ge=9, le=17)

# nama: (skema, deskripsi, fungsi). NIM selalu dari sesi, bukan dari LLM.
TOOLS = {
    "cari_alat": (CariAlat, "Cari alat beserta stoknya", lambda nim, a: s.cari_alat(a.kata)),
    "pinjam_alat": (PinjamAlat, "Pinjam alat untuk pengguna aktif", lambda nim, a: s.pinjam_alat(nim, a.alat_id, a.hari)),
    "pinjaman_saya": (Kosong, "Daftar pinjaman pengguna aktif", lambda nim, a: s.pinjaman_saya(nim)),
    "booking_lab": (BookingLab, "Pesan lab pada tanggal dan jam tertentu",
                    lambda nim, a: s.booking_lab(nim, a.lab, str(a.tanggal), a.mulai, a.selesai)),
}
SPEC = [{"type": "function", "function": {"name": n, "description": d, "parameters": m.model_json_schema()}}
        for n, (m, d, _) in TOOLS.items()]

def jalankan(nim, nama, argumen, jejak):
    if nama not in TOOLS:
        return {"error": "tool tidak dikenal"}
    model, _, fungsi = TOOLS[nama]
    try:
        args = model.model_validate_json(argumen or "{}")
    except ValueError as e:
        return {"error": f"validasi gagal: {e}"}
    for percobaan in (1, 2):
        try:
            return fungsi(nim, args)
        except ConnectionError as e:
            jejak.append(f"Retry {nama} (percobaan {percobaan}): {e}")
    return {"error": "sistem katalog sedang gangguan, hubungi laboran"}

class State(TypedDict):
    nim: str
    messages: list
    steps: int
    jejak: list
    token: int

def llm_reason(st):
    client = OpenAI(api_key=os.getenv("SUMOPOD_API_KEY"), base_url=os.getenv("SUMOPOD_BASE_URL"),
                    timeout=45, max_retries=3)
    r = client.chat.completions.create(model=os.getenv("MODEL"), messages=st["messages"],
                                       tools=SPEC, temperature=0.1)
    m = r.choices[0].message.model_dump(exclude_none=True)
    n = st["steps"] + 1
    pilih = [t["function"]["name"] for t in m.get("tool_calls") or []]
    st["jejak"].append(f"Iterasi {n}: {'memilih ' + str(pilih) if pilih else 'jawaban akhir'}")
    return {"messages": st["messages"] + [m], "steps": n,
            "token": st["token"] + (r.usage.total_tokens if r.usage else 0)}

def execute_tools(st):
    baru = []
    for t in st["messages"][-1]["tool_calls"]:
        nama = t["function"]["name"]
        hasil = jalankan(st["nim"], nama, t["function"]["arguments"], st["jejak"])
        st["jejak"].append(f"Tool {nama}: {hasil}")
        baru.append({"role": "tool", "tool_call_id": t["id"], "content": json.dumps(hasil)})
    return {"messages": st["messages"] + baru}

def rute(st):
    if st["messages"][-1].get("tool_calls") and st["steps"] < config.MAX_STEPS:
        return "execute_tools"
    return END

g = StateGraph(State)
g.add_node("llm_reason", llm_reason)
g.add_node("execute_tools", execute_tools)
g.set_entry_point("llm_reason")
g.add_conditional_edges("llm_reason", rute, {"execute_tools": "execute_tools", END: END})
g.add_edge("execute_tools", "llm_reason")
GRAF = g.compile()

def tanya(nim, pesan):
    mulai = time.time()
    sop = (f"Kamu agen layanan lab kampus. Hari ini {date.today()}. Hanya layani alat dan lab. "
           "Cek data lewat tool, jangan mengarang. Jika perlu persetujuan, sebutkan approval_id.\n"
           f"Aturan:\n{s.cari_aturan(pesan)}")
    riwayat = s.q("SELECT role, content FROM chat WHERE nim=? ORDER BY rowid DESC LIMIT 16", (nim,))[::-1]
    awal = [{"role": "system", "content": sop}, *riwayat, {"role": "user", "content": pesan}]
    st = GRAF.invoke({"nim": nim, "messages": awal, "steps": 0, "jejak": [], "token": 0})
    akhir = st["messages"][-1]
    jawab = akhir.get("content") if not akhir.get("tool_calls") else "Batas langkah tercapai."
    for role, isi in (("user", pesan), ("assistant", jawab or "")):
        s.q("INSERT INTO chat VALUES(?,?,?)", (nim, role, isi))
    return {"jawaban": jawab, "jejak": st["jejak"], "iterasi": st["steps"],
            "token": st["token"], "latensi_ms": int((time.time() - mulai) * 1000)}
