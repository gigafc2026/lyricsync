# LyricSync — Studio Lirik & Timestamp

Aplikasi desktop Windows (Python + PyQt6) untuk membuat, menyelaraskan, dan mengekspor
lirik lagu dengan timestamp yang presisi. Tampilan flat minimalis dengan mode gelap dan terang.

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB) ![PyQt6](https://img.shields.io/badge/UI-PyQt6-41CD52)

## Fitur

- **Audio lokal** — `.mp3`, `.wav`, `.flac`, `.ogg`, `.m4a` (serta `.aac`, `.opus`, `.wma`) via drag-and-drop atau file browser.
- **Pemutar internal** — play/pause/stop, seek bar, **selector Kecepatan 0.5×–1.5×** (label "Kecepatan" di baris transport, perlambat saat menandai lirik), dan **waveform interaktif** (klik/geser untuk pindah posisi).
- **Editor lirik** — tempel teks mentah atau impor `.txt`/`.lrc`/`.srt`; perubahan teks tidak menghapus timestamp yang sudah cocok.
- **Dual-mode sinkronisasi**
  - **Auto-Align AI (offline)** dengan `faster-whisper`: deteksi vokal + *forced alignment* ke baris lirik, lengkap dengan timestamp per kata. Tanpa lirik, hasil transkripsi dipakai sebagai baris.
  - **Tap-to-Sync manual**: `Spasi` untuk menandai awal/akhir baris, `↓` untuk mengakhiri baris, `Ctrl+Z` untuk membatalkan.
- **Editor timestamp presisi** — tabel baris dengan sel waktu `mm:ss.mmm` yang bisa diedit langsung, nudge ±0.1 s / ±0.5 s, **atur durasi lirik** (tombol `Durasi −0.5s / −0.1s / +0.1s / +0.5s` mengubah waktu selesai tanpa menggeser waktu mulai), "Set ke playhead", hapus waktu, dan **putar dari timestamp** (klik nomor `#` di kolom pertama untuk memutar audio mulai dari waktu baris itu).
- **Proyek `.lsync`** — simpan/buka sesi berisi path audio, seluruh baris lirik, timestamp baris, dan timestamp per kata; bisa dibuka lewat menu **Proyek** atau drag-and-drop.
- **Pratinjau langsung** — teks berjalan (scrolling) dengan highlight per kata ala karaoke, disinkronkan ke audio secara real-time.
- **Ekspor**
  - `.lrc` standar `[mm:ss.xx]`
  - Enhanced `.lrc` per kata `<mm:ss.xx>`
  - `.srt` SubRip untuk video lirik
  - **Video** `.mp4` (latar polos), `.mov` (ProRes 4444 transparan), atau `.webm` (VP9 alpha) — dirender FFmpeg dengan animasi karaoke yang sama seperti pratinjau, opsional menyertakan audio asli.

## Struktur proyek

```
run.py                        # entry point aplikasi
requirements.txt              # dependensi inti
requirements-whisper.txt      # dependensi opsional auto-align
lyricsync/
├── models.py                 # LyricLine / LyricWord
├── formats.py                # parser + ekspor LRC/Enhanced LRC/SRT
├── audio_loader.py           # ekstraksi peak waveform + thread
├── player.py                 # wrapper QMediaPlayer
├── aligner.py                # faster-whisper + algoritma forced alignment
├── project.py                # simpan/buka proyek .lsync (JSON)
└── ui/
    ├── main_window.py        # jendela utama & alur kerja
    ├── theme.py              # token warna + stylesheet (dark/light)
    ├── waveform.py           # waveform interaktif
    ├── controls.py           # transport & kecepatan
    ├── table.py              # editor timestamp
    ├── tap_panel.py          # panel tap-to-sync
    ├── lyric_render.py       # renderer karaoke (preview & video)
    ├── preview.py            # widget pratinjau langsung
    ├── video_export.py       # render video via FFmpeg
    ├── widgets.py, icon.py   # komponen kecil & ikon
```

## Menjalankan

Prasyarat: **Python 3.11–3.14, 64-bit** (disarankan 3.13) di Windows 10/11. Aplikasi inti
berjalan di 3.10+, tetapi auto-align membutuhkan `onnxruntime` yang belum tersedia untuk
**Python 3.15** maupun interpreter 32-bit.

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

Auto-align offline (opsional, model Whisper diunduh sekali saat pertama dipakai):

```bat
pip install -r requirements-whisper.txt
```

Jika instalasi berhenti dengan `No matching distribution found for onnxruntime` atau
`these package versions have conflicting dependencies`, berarti interpreter yang aktif
belum didukung `onnxruntime` (dependensi wajib `faster-whisper`). Periksa versi dan
arsitekturnya:

```bat
python -c "import sys, platform; print(sys.version); print(platform.architecture())"
```

Perbaikannya: pasang **Python 3.13 64-bit** dari python.org, buat venv baru, lalu ulangi
`pip install -r requirements.txt` dan `pip install -r requirements-whisper.txt`.
Tanpa Whisper aplikasi tetap berjalan penuh kecuali tombol Auto-Align; sinkronisasi manual
dengan `Spasi`/`↓` tidak terpengaruh.

Catatan:

- Waveform dan ekspor video memakai FFmpeg. `imageio-ffmpeg` sudah menyertakan binary FFmpeg, jadi tidak perlu instalasi manual; jika FFmpeg sistem tersedia di `PATH`, itu yang dipakai lebih dulu.
- Pemutaran audio memakai codec Windows (Media Foundation). MP3/WAV berjalan di semua edisi; FLAC/OGG/M4A bergantung pada codec yang terpasang. Waveform tetap dapat ditampilkan lewat FFmpeg.
- Whisper berjalan lokal tanpa koneksi internet setelah model tersimpan (default `small`; pilih `tiny`/`base`/`medium` di dialog).

## Pintasan keyboard

| Tombol | Fungsi |
| --- | --- |
| `Spasi` | Tandai awal baris; tekan lagi untuk menandai akhir dan lanjut |
| `↓` | Akhiri baris saat ini dan lanjut ke baris berikutnya |
| `Ctrl+Z` | Batalkan penandaan terakhir |
| `Ctrl+Space` | Putar / jeda |
| `[` / `]` | Perlambat / percepat pemutaran (0.5×–1.5×) |
| `←` / `→` | Geser audio ±1 detik |
| `Ctrl+O` | Buka audio |
| `Ctrl+I` | Impor lirik |
| `Ctrl+Enter` | Terapkan teks lirik dari editor |
| `Ctrl+Shift+A` | Auto-Align AI |
| `Ctrl+Shift+S` | Simpan proyek (`.lsync`) |
| `Ctrl+Shift+O` | Buka proyek (`.lsync`) |
| `Ctrl+S` | Ekspor LRC standar |

Pintasan tap otomatis non-aktif saat kursor berada di kolom teks agar pengetikan lirik tetap normal.

## Alur kerja singkat

1. **Buka Audio** (atau tarik file ke jendela) → waveform muncul.
2. Tempel lirik di tab **Teks Lirik** → **Terapkan Lirik**.
3. Pilih salah satu:
   - **Auto-Align AI** → pilih model & bahasa → tunggu proses selesai, atau
   - putar lagu lalu tekan `Spasi` tepat saat setiap baris dimulai dan berakhir.
4. Koreksi di tab **Timestamp** (edit sel waktu, tombol ±0.1 s, atau "Set ke playhead").
5. Periksa **Pratinjau Langsung**, lalu **Ekspor** ke LRC / Enhanced LRC / SRT / video.
6. Simpan sesi lewat **Proyek → Simpan proyek** agar bisa dilanjutkan kapan saja; buka kembali dengan **Proyek → Buka proyek** atau drag-and-drop file `.lsync`.

Proyek `.lsync` adalah JSON yang menyimpan path audio (absolut), teks lirik, timestamp baris, dan timestamp kata. Jika file audio dipindahkan, proyek tetap terbuka dengan liriknya dan aplikasi memberi tahu bahwa audio perlu dibuka ulang secara manual.

## Mengemas menjadi `.exe` (Windows)

```bat
pip install pyinstaller
pyinstaller --noconfirm --windowed --name LyricSync ^
  --collect-all PyQt6 ^
  --collect-all imageio_ffmpeg ^
  run.py
```

Hasil ada di `dist\LyricSync\LyricSync.exe`.

Jika ingin menyertakan auto-align Whisper (ukuran build jauh lebih besar):

```bat
pyinstaller --noconfirm --windowed --name LyricSync ^
  --collect-all PyQt6 ^
  --collect-all faster_whisper ^
  --collect-all ctranslate2 ^
  --collect-all tokenizers ^
  --collect-all imageio_ffmpeg ^
  run.py
```

Ikon aplikasi sudah digambar otomatis saat runtime, jadi tidak perlu file ikon. Jika ingin ikon kustom,
tambahkan `--icon path\ke\ikon.ico` pada perintah PyInstaller.
