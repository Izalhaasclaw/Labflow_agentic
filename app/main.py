from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from app import agent, service as s

if not Path(s.DB).exists():
    s.reset()
app = FastAPI(title="LabFlow AI")

class Chat(BaseModel):
    nim: str
    pesan: str

@app.get("/", response_class=HTMLResponse)
def home():
    return Path("app/index.html").read_text(encoding="utf-8")

@app.post("/chat")
def chat(c: Chat):
    try:
        return agent.tanya(c.nim, c.pesan)
    except Exception as e:
        raise HTTPException(500, f"Agen gagal: {e}")

@app.get("/antrean")
def antrean():
    return s.q("SELECT * FROM antrean WHERE status='PENDING'")

@app.post("/antrean/{aid}")
def putuskan(aid: str, setuju: bool):
    return s.putuskan(aid, setuju)

@app.post("/gangguan")
def gangguan(aktif: bool):
    s.FAULT["katalog"] = aktif
    return s.FAULT

@app.post("/reset")
def reset():
    s.reset()
    return {"ok": True}
