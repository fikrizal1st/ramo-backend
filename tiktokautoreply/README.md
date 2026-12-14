# TikTok Auto Reply Bot (Playwright)

## Deskripsi
Script ini digunakan untuk membalas komentar secara otomatis pada video TikTok menggunakan Playwright dalam mode mobile (iPhone). Script akan:
- Membuka video TikTok (contoh: https://www.tiktok.com/@jemua2020/photo/7592839875825618196)
- Membuka bagian komentar
- Mencari komentar berdasarkan teks
- Membalas komentar tersebut dengan simulasi pengetikan manual (seperti manusia)

## Prasyarat
- Python 3.8+
- Playwright

## Instalasi

1. Install Playwright dan dependensi:
   ```bash
   pip install playwright
   playwright install
   ```

2. Simpan script `auto_reply_playwright.py` ke folder `tiktokautoreply/`.

## Cara Pakai

Edit bagian berikut pada script:
```python
video_url = "https://www.tiktok.com/@jemua2020/photo/7592839875825618196"
target_comment_text = "masukkan teks komentar yang dicari di sini"
reply_text = "masukkan balasan di sini"
```

Lalu jalankan:
```bash
python tiktokautoreply/auto_reply_playwright.py
```

## Catatan Penting
- Pastikan login TikTok jika diperlukan (bisa tambahkan logic login/cookies jika dibutuhkan).
- Script ini berjalan dalam mode mobile (iPhone viewport & user agent).
- Simulasi pengetikan dilakukan dengan delay antar karakter agar menyerupai manusia.
- Jika selector TikTok berubah, sesuaikan selector pada script.

## Lisensi
Lihat file LICENSE.
