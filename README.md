# LabFlow AI

Agen AI untuk layanan peminjaman alat dan pemesanan lab kampus. Pengguna cukup menulis permintaan dengan bahasa sehari-hari, lalu agen memilih tool, membaca hasilnya, dan menjawab. Aksi berisiko tidak dijalankan langsung, tetapi menunggu persetujuan laboran.

Proyek ini dibuat untuk mata kuliah Machine Learning, mengikuti pola arsitektur modul praktikum Agentic AI (studi kasus LibFlow AI) dengan domain yang berbeda.

## Fitur

- Siklus agen dengan LangGraph, maksimal 8 iterasi
- 4 tool dengan validasi argumen Pydantic
- Pencarian aturan dengan BM25 dari `policy/aturan.md`
- Persetujuan laboran (human-in-the-loop)
- Idempotensi agar permintaan ganda tidak mengurangi stok dua kali
- Retry saat katalog gangguan
- Riwayat percakapan (16 pesan terakhir per anggota)
- Jejak agen, jumlah iterasi, token, dan latensi
- Tiket peminjaman berupa file teks

## Teknologi

Python 3.11+, FastAPI, Uvicorn, LangGraph, Pydantic, SQLite, HTML/CSS/JavaScript, dan Gemini API melalui endpoint yang kompatibel dengan OpenAI.

## Arsitektur

```mermaid
flowchart LR
    A[Pesan pengguna] --> B[llm_reason]
    B -->|ada tool_calls| C[execute_tools]
    C --> B
    B -->|jawaban akhir atau batas 8| D[Selesai]
```

## Struktur folder

```
labflow/
├─ app/
│  ├─ agent.py      # graf LangGraph, tool, dan prompt
│  ├─ service.py    # logika bisnis, database, BM25
│  ├─ config.py     # batas aturan
│  ├─ main.py       # API FastAPI
│  └─ index.html    # tampilan web
├─ policy/aturan.md
├─ tests/test_service.py
├─ .env.example
└─ requirements.txt
```

## Instalasi (Windows, Command Prompt)

```
git clone 
cd labflow-ai
python -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
copy .env.example .env
```

Linux/macOS: aktifkan dengan `source .venv/bin/activate` dan salin dengan `cp`.

## Konfigurasi

Buat API key di Google AI Studio, lalu isi `.env`:

```
SUMOPOD_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
SUMOPOD_API_KEY=kunci-milikmu
MODEL=gemini-3.5-flash-lite
```

Nama variabel `SUMOPOD_` mengikuti modul, tetapi isinya bisa diarahkan ke penyedia lain yang kompatibel dengan OpenAI. Jangan pernah mengunggah `.env`.

## Menjalankan

```
python -m uvicorn app.main:app --reload
```

Buka http://127.0.0.1:8000. Hentikan dengan `Ctrl+C`.

## Tool agen

| Tool | Fungsi |
|---|---|
| `cari_alat` | Mencari alat dan stoknya |
| `pinjam_alat` | Meminjam alat untuk pengguna aktif |
| `pinjaman_saya` | Menampilkan pinjaman pengguna aktif |
| `booking_lab` | Memesan LAB-A atau LAB-B, pukul 08.00–17.00 |

NIM diambil dari sesi, bukan dari model, sehingga model tidak bisa mengakses data anggota lain lewat tool.

## Aturan pengaman

Peminjaman masuk antrean persetujuan laboran jika:
- anggota punya denda,
- nilai alat lebih dari Rp5.000.000, atau
- lama pinjam lebih dari 3 hari.

Jika stok habis, agen menerima daftar alternatif sekategori. Jadwal lab yang bentrok ditolak.

## Data contoh

| Anggota | NIM | Denda |
|---|---|---|
| Andi | 2301001 | Rp0 |
| Sinta | 2301002 | Rp10.000 |

| Kode | Alat | Stok | Harga |
|---|---|---|---|
| AL-01 | Arduino Uno | 5 | Rp250.000 |
| AL-02 | Raspberry Pi 5 | 0 | Rp1.500.000 |
| AL-03 | Kamera DSLR | 1 | Rp8.000.000 |
| AL-04 | Multimeter | 4 | Rp200.000 |

## Skenario uji

| Anggota | Pesan | Hasil yang diharapkan |
|---|---|---|
| Andi | Pinjam AL-01 2 hari | Berhasil, dapat tiket |
| Andi | Pesan yang sama sekali lagi | Tiket sama |
| Andi | Pinjam Raspberry Pi 1 hari | Stok habis, ada alternatif |
| Andi | Pinjam Kamera DSLR 1 hari | Menunggu persetujuan |
| Sinta | Pinjam multimeter 1 hari | Menunggu persetujuan |
| Andi | Booking LAB-A besok jam 9 sampai 11 | Berhasil |
| Sinta | Booking LAB-A besok jam 10 sampai 12 | Bentrok |

## API

| Method | Endpoint | Fungsi |
|---|---|---|
| POST | `/chat` | Mengirim pesan ke agen |
| GET | `/antrean` | Daftar permintaan yang menunggu |
| POST | `/antrean/{id}?setuju=true` | Menyetujui atau menolak |
| POST | `/gangguan?aktif=true` | Simulasi katalog mati |
| POST | `/reset` | Mengembalikan data awal |

## Pengujian

```
python -m pytest -v
```

Ada 5 unit test untuk logika bisnis: idempotensi, stok habis, alat mahal, penolakan karena denda, dan jadwal bentrok. Test tidak memerlukan API key.

## Keterbatasan

- Belum ada login, anggota dipilih dari halaman web.
- Endpoint persetujuan dan reset belum diamankan.
- Hanya untuk demo lokal.
- Paket gratis API punya batas pemakaian.
  