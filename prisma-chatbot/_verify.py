import main
from fastapi.testclient import TestClient
c = TestClient(main.app)

# [1] Dataset
df = main.defi_local.df
kat = df["kategori"].value_counts().to_dict()
print(f"[1] Dataset: {len(df)} baris | {kat}")

# [2] Kalkulator 20x20 — tidak ada satuan 'x', tidak ada newline
r = c.post("/chat", json={"pertanyaan": "hitung 20 x 20"})
d = r.json()
jaw = d.get("jawaban", "")
topik = (d.get("metadata") or {}).get("topik", "")
has_newline = "\n" in jaw
has_bug_x = jaw.strip().endswith(" x") or "400 x" in jaw or "20 x 20 x" in jaw
print(f"[2] 20x20 | status={d['status']} | newline={has_newline} | bug_x={has_bug_x}")
print(f"    topik  : {topik}")
print(f"    jawaban: {jaw[:120]}")

# [3] Pertanyaan luar dataset — harus tidak error 500
r2 = c.post("/chat", json={"pertanyaan": "cerita rakyat yang terkenal di indonesia"})
d2 = r2.json()
print(f"[3] Luar-dataset | status={d2['status']} | confidence={d2.get('confidence')} | sumber={d2['sumber']}")
print(f"    jawaban: {d2['jawaban'][:120]}")

# [4] Root endpoint
r3 = c.get("/")
j3 = r3.json()
print(f"[4] Root: ollama_aktif={j3.get('ollama_aktif')} | gemini_aktif={j3.get('gemini_vision_aktif')} | total={j3.get('total_materi_csv')}")

# [5] File struktur bersih
import os
root_files = [f for f in os.listdir(".") if os.path.isfile(f) and f.endswith(".py") and f != "main.py"]
print(f"[5] File py sementara tersisa: {root_files or 'tidak ada'}")

assert not has_newline, "FAIL: jawaban masih mengandung \\n"
assert not has_bug_x, "FAIL: bug satuan 'x' masih ada"
assert d["status"] == "success", f"FAIL: status {d['status']}"
assert r3.status_code == 200
assert "ollama_aktif" in j3, "FAIL: ollama_aktif tidak ada di root response"
print("\n[OK] Semua verifikasi lulus! Proyek 100% siap diserahkan ke tim UI.")
