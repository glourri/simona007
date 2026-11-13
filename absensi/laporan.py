# =====================================================================
# 🆕 BARU (Kajol) - Menu LAPORAN (guru & admin)
#
# Semua unduhan ada di sini (tombol Excel di halaman lain sudah dihapus).
# Format Excel absensi = BUKU ABSEN MANUAL, sama persis dengan contoh
# "data_absen_24_25.xlsx":
#   - 1 sheet per bulan, nama sheet "November 26"
#   - ✏️ DIUBAH (Revisi): di atas tabel ada judul (baris 1) + periode (baris 2), tabel mulai baris 4
#   - kolom: No (S01, S02, ...) | Nama Anak | L/P | tanggal 1..akhir bulan | S | I | A | Jumlah
#   - isi kotak: H / S / I / A, Minggu = "M", hari libur = "Libur"
#   - ✏️ DIUBAH (Kajol): di bawah tabel ada daftar keterangan libur bulan itu (dari Pengaturan > Hari Libur)
#   - S biru, I hijau, A merah (tulisan putih); M & Libur kotak pink tulisan merah tua
#   - S, I, A, Jumlah pakai RUMUS Excel (COUNTIF), jadi kalau guru membetulkan
#     isi kotak langsung di Excel, angkanya ikut berubah sendiri
#
# Pilihan unduhan:
#   - 1 Bulan    -> 1 sheet
#   - 1 Semester -> 6 sheet (Juli-Desember atau Januari-Juni)
# Yang ditulis hanya absen berstatus "Selesai" (draft dibiarkan kosong).
# =====================================================================
import calendar
import datetime

from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from master.models import Kelas, Periode, Siswa

from .models import HariLibur, KehadiranSiswa, SesiAbsensi
from .views import BULAN, bulan_semester

# ---------- Gaya sel (warna diambil dari contoh file buku absen) ----------
GARIS = Side(style='thin', color='000000')
BINGKAI = Border(left=GARIS, right=GARIS, top=GARIS, bottom=GARIS)
TENGAH = Alignment(horizontal='center', vertical='center')
WARNA_STATUS = {
    'S': ('0033CC', 'FFFFFF'),       # Sakit : biru tua, tulisan putih
    'I': ('008000', 'FFFFFF'),       # Izin  : hijau, tulisan putih
    'A': ('C00000', 'FFFFFF'),       # Alpa  : merah, tulisan putih
    'M': ('FFC0C0', '960000'),       # Minggu: pink, tulisan merah tua
    'Libur': ('FFC0C0', '960000'),   # Libur : pink, tulisan merah tua
}


def warnai(sel, kode):
    """Beri warna sel sesuai kode (H tidak diwarnai)."""
    if kode in WARNA_STATUS:
        latar, huruf = WARNA_STATUS[kode]
        sel.fill = PatternFill('solid', fgColor=latar)
        sel.font = Font(color=huruf)


def isi_sheet(lembar, kelas, tahun, bulan):
    """Mengisi satu sheet = satu bulan buku absen untuk satu kelas."""
    jumlah_hari = calendar.monthrange(tahun, bulan)[1]
    awal, akhir = datetime.date(tahun, bulan, 1), datetime.date(tahun, bulan, jumlah_hari)

    # 1) Status tiap siswa tiap tanggal (hanya absen Selesai) -> {(siswa_id, tanggal): 'H'}
    status = {
        (k.siswa_id, k.sesi.tanggal): k.status
        for k in KehadiranSiswa.objects.filter(
            sesi__kelas=kelas, sesi__status=SesiAbsensi.Status.SELESAI,
            sesi__tanggal__range=(awal, akhir),
        ).select_related('sesi')
    }
    # 2) Siswa: yang aktif di kelas ini + yang punya catatan di bulan ini (mis. sudah pindah)
    ada_catatan = {sid for sid, _ in status}
    siswa_list = list(
        Siswa.objects.filter(Q(kelas=kelas, aktif=True) | Q(id__in=ada_catatan)).order_by('nama_lengkap')
    )
    # 3) ✏️ DIUBAH: hari libur yang menyentuh bulan ini (dari Pengaturan > Hari Libur)
    #    -> set tanggal libur (untuk kotak "Libur") + daftar keterangannya (untuk ditulis di bawah tabel)
    daftar_libur = list(HariLibur.objects.filter(tanggal_mulai__lte=akhir, tanggal_selesai__gte=awal)
                        .order_by('tanggal_mulai'))
    libur = set()
    for l in daftar_libur:
        tgl = max(l.tanggal_mulai, awal)
        while tgl <= min(l.tanggal_selesai, akhir):
            libur.add(tgl)
            tgl += datetime.timedelta(days=1)

    # ---------- ✏️ DIUBAH (Revisi): judul & periode di atas tabel ----------
    hari_selesai = len({tgl for _, tgl in status})    # jumlah hari yang absennya sudah Selesai
    lembar.append([f'Rekap Kehadiran Kelas {kelas.nama} - SDN 007 Loa Janan'])
    lembar.append([f'Periode: {BULAN[bulan - 1]} {tahun} ({hari_selesai} hari absen selesai)'])
    lembar.append([])                                 # baris 3 kosong sebagai jarak
    lembar['A1'].font = Font(bold=True, size=12)
    BARIS_KEPALA = 4                                  # tabel mulai baris 4

    # ---------- Baris judul kolom ----------
    kepala = ['No', 'Nama Anak', 'L/P'] + list(range(1, jumlah_hari + 1)) + ['S', 'I', 'A', 'Jumlah']
    lembar.append(kepala)
    kol_s = 3 + jumlah_hari + 1                       # nomor kolom "S"
    for sel in lembar[BARIS_KEPALA]:
        sel.alignment, sel.border = TENGAH, BINGKAI
        warnai(sel, sel.value if sel.column in (kol_s, kol_s + 1, kol_s + 2) else None)

    # ---------- Satu baris per siswa ----------
    for nomor, siswa in enumerate(siswa_list, start=1):
        baris_ke = BARIS_KEPALA + nomor               # siswa ke-1 di baris 5, dst.
        isi = [f'S{nomor:02d}', siswa.nama_lengkap, (siswa.jenis_kelamin or '')[:1].upper()]
        for hari in range(1, jumlah_hari + 1):
            tgl = datetime.date(tahun, bulan, hari)
            if tgl.weekday() == 6:
                isi.append('M')
            elif tgl in libur:
                isi.append('Libur')
            else:
                isi.append(status.get((siswa.id, tgl), ''))   # kosong = belum diabsen / draft
        lembar.append(isi)

        # Rumus S, I, A, Jumlah (ikut berubah kalau isi kotak diubah di Excel)
        kol_awal = get_column_letter(4)
        kol_akhir = get_column_letter(3 + jumlah_hari)
        rentang = f'{kol_awal}{baris_ke}:{kol_akhir}{baris_ke}'
        for geser, kode in enumerate(['S', 'I', 'A']):
            lembar.cell(row=baris_ke, column=kol_s + geser, value=f'=COUNTIF({rentang},"{kode}")')
        huruf_s = get_column_letter(kol_s)
        huruf_a = get_column_letter(kol_s + 2)
        lembar.cell(row=baris_ke, column=kol_s + 3, value=f'=SUM({huruf_s}{baris_ke}:{huruf_a}{baris_ke})')

        for sel in lembar[baris_ke]:
            sel.border = BINGKAI
            if sel.column != 2:                       # nama rata kiri, lainnya rata tengah
                sel.alignment = TENGAH
            warnai(sel, sel.value)

    # ---------- 🆕 BARU (Kajol): keterangan libur di bawah tabel ----------
    # Contoh: "Libur: 17 Agustus - Libur Nasional HUT RI" / "Libur: 22-24 Desember - Libur Semester"
    baris_ket = BARIS_KEPALA + len(siswa_list) + 2       # 1 baris kosong setelah siswa terakhir
    for l in daftar_libur:
        mulai, selesai = max(l.tanggal_mulai, awal), min(l.tanggal_selesai, akhir)
        tanggal = f'{mulai.day}' if mulai == selesai else f'{mulai.day}-{selesai.day}'
        sel = lembar.cell(row=baris_ket, column=2, value=f'Libur: {tanggal} {BULAN[bulan - 1]} - {l.keterangan}')
        sel.font = Font(italic=True, color='960000')
        baris_ket += 1

    # ---------- Lebar kolom ----------
    lembar.column_dimensions['A'].width = 5
    lembar.column_dimensions['B'].width = 28
    lembar.column_dimensions['C'].width = 4
    for kolom in range(4, kol_s + 3):
        lembar.column_dimensions[get_column_letter(kolom)].width = 4.5
    lembar.column_dimensions[get_column_letter(kol_s + 3)].width = 8
    lembar.freeze_panes = 'D5'                        # judul kolom & nama tetap terlihat saat digulir


def nama_sheet(tahun, bulan):
    """(2026, 11) -> 'November 26' (sama dengan contoh buku absen)."""
    return f'{BULAN[bulan - 1]} {str(tahun)[2:]}'


def buku_absen_excel(kelas, daftar_bulan, nama_file):
    """Satu file Excel, satu sheet per bulan di daftar_bulan [(tahun, bulan), ...]."""
    buku = Workbook()
    buku.remove(buku.active)
    for tahun, bulan in daftar_bulan:
        isi_sheet(buku.create_sheet(nama_sheet(tahun, bulan)), kelas, tahun, bulan)

    jawaban = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    jawaban['Content-Disposition'] = f'attachment; filename="{nama_file}"'
    buku.save(jawaban)
    return jawaban


# ---------------------------------------------------------------------
# HALAMAN LAPORAN
# ---------------------------------------------------------------------
@login_required
def laporan(request):
    pengguna = request.user
    hari_ini = timezone.localdate()

    # Guru hanya boleh kelas perwaliannya, admin boleh semua kelas
    if pengguna.peran == 'admin':
        daftar_kelas = list(Kelas.objects.order_by('nama'))
    else:
        daftar_kelas = list(pengguna.kelas_perwalian.order_by('nama'))
    kelas = next((k for k in daftar_kelas if str(k.pk) == request.GET.get('kelas')),
                 daftar_kelas[0] if daftar_kelas else None)

    semua_periode = list(Periode.objects.order_by('-tahun_ajaran', '-semester'))
    periode = next((p for p in semua_periode if str(p.pk) == request.GET.get('semester')), None)
    if periode is None:
        periode = next((p for p in semua_periode if p.aktif), semua_periode[0] if semua_periode else None)

    # Pilihan bulan = 6 bulan di semester yang dipilih
    daftar_bulan = bulan_semester(periode) if periode else []
    pilihan_bulan = [{'nilai': f'{t}-{b:02d}', 'label': f'{BULAN[b - 1]} {t}'} for t, b in daftar_bulan]
    bulan_dipilih = request.GET.get('bulan')
    if bulan_dipilih not in [p['nilai'] for p in pilihan_bulan]:
        kunci_ini = hari_ini.strftime('%Y-%m')
        semua_kunci = [p['nilai'] for p in pilihan_bulan]
        bulan_dipilih = kunci_ini if kunci_ini in semua_kunci else (semua_kunci[0] if semua_kunci else '')

    # ---------- Tombol unduh ----------
    unduh = request.GET.get('unduh')
    if kelas and periode and unduh in ('bulan', 'semester'):
        nama_kelas = kelas.nama.replace(' ', '')
        if unduh == 'bulan' and bulan_dipilih:
            tahun, bulan = map(int, bulan_dipilih.split('-'))
            return buku_absen_excel(kelas, [(tahun, bulan)],
                                    f'Absensi_{nama_kelas}_{BULAN[bulan - 1]}_{tahun}.xlsx')
        if unduh == 'semester':
            return buku_absen_excel(kelas, daftar_bulan,
                                    f'Absensi_{nama_kelas}_Semester{periode.semester}_'
                                    f'{periode.tahun_ajaran.replace("/", "-")}.xlsx')

    return render(request, 'absensi/laporan.html', {
        'menu_aktif': 'laporan',
        'kerangka': 'base_admin.html' if pengguna.peran == 'admin' else 'base_guru.html',
        'periode': Periode.objects.filter(aktif=True).first(),   # dipakai sidebar guru
        'daftar_kelas': daftar_kelas,
        'kelas': kelas,
        'semua_periode': semua_periode,
        'periode_dipilih': periode,
        'pilihan_bulan': pilihan_bulan,
        'bulan_dipilih': bulan_dipilih,
    })
