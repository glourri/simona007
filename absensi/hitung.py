"""
"Buku rumus" absensi: dipakai Dashboard Admin, Monitoring, Rekap, dan Dashboard Guru.
Semua hitungan ditaruh di satu file supaya rumusnya SAMA di semua halaman.
Yang dihitung HANYA absen berstatus Selesai (sesuai kesepakatan).
"""
from django.db.models import Count, F, Q
from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .models import KehadiranSiswa


# ===== FUNGSI BARU: total H/S/I/A dari sekumpulan sesi absen =====
def hitung_status(sesi_qs):
    return KehadiranSiswa.objects.filter(sesi__in=sesi_qs).aggregate(
        H=Count('pk', filter=Q(status='H')),
        S=Count('pk', filter=Q(status='S')),
        I=Count('pk', filter=Q(status='I')),
        A=Count('pk', filter=Q(status='A')),
    )


# ===== FUNGSI BARU: persentase hadir (1 angka desimal), None kalau belum ada data =====
def persen_hadir(sesi_qs):
    jumlah = hitung_status(sesi_qs)
    total = jumlah['H'] + jumlah['S'] + jumlah['I'] + jumlah['A']
    if not total:
        return None
    # RUMUS SEMENTARA (menunggu konfirmasi Mba Anjar): Hadir / semua catatan x 100
    return round(jumlah['H'] * 100 / total, 1)


# ===== FUNGSI BARU: nama warna bar persentase (dipakai CSS) =====
def warna_persen(persen):
    if persen is None:
        return ''
    if persen >= 90:
        return 'baik'
    if persen >= 75:
        return 'sedang'
    return 'kurang'


# ===== FUNGSI BARU: rekap H/S/I/A + persentase untuk setiap siswa =====
def rekap_per_siswa(sesi_qs, siswa_qs):
    hitungan = (
        KehadiranSiswa.objects.filter(sesi__in=sesi_qs)
        .values('siswa_id')
        .annotate(
            H=Count('pk', filter=Q(status='H')),
            S=Count('pk', filter=Q(status='S')),
            I=Count('pk', filter=Q(status='I')),
            A=Count('pk', filter=Q(status='A')),
        )
    )
    peta = {h['siswa_id']: h for h in hitungan}
    hasil = []
    for siswa in siswa_qs:
        h = peta.get(siswa.pk, {})
        hadir, sakit, izin, alpa = h.get('H', 0), h.get('S', 0), h.get('I', 0), h.get('A', 0)
        total = hadir + sakit + izin + alpa
        persen = round(hadir * 100 / total) if total else None
        hasil.append({'siswa': siswa, 'H': hadir, 'S': sakit, 'I': izin, 'A': alpa,
                      'persen': persen, 'warna': warna_persen(persen)})
    return hasil


# ===== FUNGSI BARU: siswa dengan Alpa terbanyak (untuk kotak "Perlu Perhatian") =====
def siswa_alpa_terbanyak(sesi_qs, jumlah=3):
    return list(
        KehadiranSiswa.objects.filter(sesi__in=sesi_qs, status='A')
        .values(nama=F('siswa__nama_lengkap'), kelas=F('siswa__kelas__nama'))
        .annotate(jumlah_alpa=Count('pk'))
        .order_by('-jumlah_alpa', 'nama')[:jumlah]
    )


# ===== FUNGSI BARU: file Excel rekap (dengan kolom Kelas, untuk admin) =====
def excel_rekap(judul, keterangan, baris, nama_file):
    buku = Workbook()
    lembar = buku.active
    lembar.title = 'Rekap'
    lembar.append([judul])
    lembar.append([keterangan])
    lembar.append([])
    lembar.append(['No', 'Nama Siswa', 'NIS', 'Kelas', 'Hadir', 'Sakit', 'Izin', 'Alpa', '% Hadir'])
    for nomor, r in enumerate(baris, start=1):
        lembar.append([
            nomor, r['siswa'].nama_lengkap, r['siswa'].nis, r['siswa'].kelas.nama,
            r['H'], r['S'], r['I'], r['A'],
            r['persen'] if r['persen'] is not None else '-',
        ])

    lembar['A1'].font = Font(bold=True, size=14)
    for sel in lembar[4]:
        sel.font = Font(bold=True, color='FFFFFF')
        sel.fill = PatternFill('solid', fgColor='0F766E')
        sel.alignment = Alignment(horizontal='center')
    for kolom, lebar in {'A': 6, 'B': 32, 'C': 14, 'D': 8, 'E': 9, 'F': 9, 'G': 9, 'H': 9, 'I': 10}.items():
        lembar.column_dimensions[kolom].width = lebar
    lembar.freeze_panes = 'A5'

    jawaban = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    jawaban['Content-Disposition'] = f'attachment; filename="{nama_file}"'
    buku.save(jawaban)
    return jawaban