"""
impor_april.py - PEMBACA file absen dari April (Excel). TIDAK menyentuh database.

Dipakai oleh: absensi/management/commands/impor_data_april.py
Dipisah supaya bagian baca-file bisa dites sendiri tanpa Django.

Bentuk file absen April (satu sheet = satu bulan, mis. "Juli 24"):
  kolom: No | Nama Anak | L/P | 1 | 2 | ... | 31 | S | I | A | Jumlah
  isi tanggal: H, S, I, A (hari sekolah), M (Minggu), Libur (libur sekolah)
"""
import datetime

from openpyxl import load_workbook

# nama bulan di judul sheet -> nomor bulan
BULAN = {
    'januari': 1, 'februari': 2, 'maret': 3, 'april': 4, 'mei': 5, 'juni': 6,
    'juli': 7, 'agustus': 8, 'september': 9, 'oktober': 10, 'november': 11, 'desember': 12,
}


# ===== FUNGSI BARU: "Juli 24" -> (7, 2024) =====
def _bulan_tahun(judul_sheet):
    nama, tahun2 = judul_sheet.strip().split()
    return BULAN[nama.lower()], 2000 + int(tahun2)


# ===== FUNGSI BARU: baca satu file absen April =====
def baca_absen(path):
    """
    Hasil (dict):
      'siswa'    : [{'no': 'S01', 'nama': ..., 'jk': 'L'/'P'}, ...]
      'hari'     : {tanggal: {'S01': 'H', 'S02': 'A', ...}}   hanya HARI SEKOLAH
      'libur'    : set tanggal libur sekolah (hari Minggu tidak ikut, sudah otomatis libur di SIMONA)
      'catatan'  : daftar peringatan (teks) untuk ditampilkan ke pengguna
    Kalau ada yang janggal (nama beda antar sheet, kode tak dikenal), berhenti dengan ValueError
    supaya tidak ada data yang diam-diam salah.
    """
    buku = load_workbook(path, data_only=True)
    siswa = None
    hari = {}
    libur = set()
    catatan = []
    kosong_jadi_hadir = 0

    for ws in buku.worksheets:
        bulan, tahun = _bulan_tahun(ws.title)
        baris = list(ws.iter_rows(values_only=True))
        judul = baris[0]
        kolom_tanggal = [j for j, h in enumerate(judul) if isinstance(h, int)]
        data = [r for r in baris[1:] if r[1]]

        # daftar siswa harus SAMA di semua sheet
        daftar = [{'no': str(r[0]).strip(), 'nama': str(r[1]).strip(), 'jk': str(r[2]).strip()} for r in data]
        if siswa is None:
            siswa = daftar
        elif daftar != siswa:
            raise ValueError(f'Daftar siswa di sheet "{ws.title}" berbeda dari sheet pertama.')

        for j in kolom_tanggal:
            try:
                tanggal = datetime.date(tahun, bulan, judul[j])
            except ValueError:
                continue    # mis. tanggal 31 di bulan 30 hari
            isi = [None if r[j] is None else str(r[j]).strip() for r in data]
            himpunan = set(isi)

            if himpunan == {'Libur'}:
                if tanggal.weekday() != 6:          # Minggu diabaikan
                    libur.add(tanggal)
            elif himpunan == {'M'}:
                if tanggal.weekday() != 6:
                    catatan.append(f'{tanggal}: ditandai M (Minggu) padahal bukan hari Minggu - dilewati.')
            elif himpunan == {None}:
                catatan.append(f'{tanggal}: kosong untuk semua siswa - dilewati.')
            else:
                # hari sekolah: isinya harus H/S/I/A (kosong dianggap hadir, sesuai kesepakatan dengan April)
                peta = {}
                for s, nilai in zip(daftar, isi):
                    if nilai is None:
                        nilai = 'H'
                        kosong_jadi_hadir += 1
                    if nilai not in ('H', 'S', 'I', 'A'):
                        raise ValueError(f'{tanggal}, {s["nama"]}: kode "{nilai}" tidak dikenal.')
                    peta[s['no']] = nilai
                hari[tanggal] = peta

    if kosong_jadi_hadir:
        catatan.append(f'{kosong_jadi_hadir} sel kosong di hari sekolah dianggap Hadir.')
    return {'siswa': siswa, 'hari': hari, 'libur': libur, 'catatan': catatan}


# ===== FUNGSI BARU: gabungkan tanggal libur berurutan jadi rentang =====
def gabung_libur(tanggal_libur):
    """[2024-07-01, 2024-07-02, 2024-07-04] -> [(1 Jul, 2 Jul), (4 Jul, 4 Jul)].
    Hari Minggu di antara dua hari libur dianggap menyambung (Sabtu libur, Minggu, Senin libur = satu rentang)."""
    urut = sorted(tanggal_libur)
    hasil = []
    for t in urut:
        if hasil:
            terakhir = hasil[-1][1]
            antara = [terakhir + datetime.timedelta(days=k) for k in range(1, (t - terakhir).days)]
            if (t - terakhir).days == 1 or (antara and all(a.weekday() == 6 for a in antara)):
                hasil[-1] = (hasil[-1][0], t)
                continue
        hasil.append((t, t))
    return hasil
