import pytest
from app import service as s

@pytest.fixture(autouse=True)
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(s, "DB", str(tmp_path / "t.db"))
    s.reset()
    monkeypatch.setattr(s.Path, "write_text", lambda *a, **k: 0)

def test_pinjam_idempoten():
    a = s.pinjam_alat("2301001", "AL-01", 2)
    b = s.pinjam_alat("2301001", "AL-01", 2)
    assert a["tiket"] == b["tiket"] and b["idempotent_replay"]
    assert s.cari_alat("Arduino")[0]["stok"] == 4

def test_stok_habis_ada_alternatif():
    assert s.pinjam_alat("2301001", "AL-02", 1)["alternatif"][0]["id"] == "AL-01"

def test_alat_mahal_butuh_persetujuan():
    r = s.pinjam_alat("2301001", "AL-03", 1)
    assert "approval_id" in r
    assert s.putuskan(r["approval_id"], True)["status"] == "DISETUJUI"

def test_denda_ditolak_laboran():
    r = s.pinjam_alat("2301002", "AL-01", 1)
    assert s.putuskan(r["approval_id"], False)["status"] == "DITOLAK"
    assert s.pinjaman_saya("2301002") == []

def test_lab_bentrok():
    s.booking_lab("2301001", "LAB-A", "2030-01-01", 9, 11)
    assert s.booking_lab("2301002", "LAB-A", "2030-01-01", 10, 12)["error"] == "bentrok"
