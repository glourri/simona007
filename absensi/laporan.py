# =====================================================================
# ✏️ DIUBAH (Kajol, Revisi bimbingan) - UNDUH EXCEL BUKU ABSEN
#
# Menu "Laporan" DIHAPUS. Tombol "Unduh Excel" sekarang ada langsung di:
#   - Admin : Rekap Kehadiran        (boleh pilih 1 kelas ATAU "Semua kelas")
#   - Guru  : Riwayat & Rekap Absensi (hanya kelas perwaliannya)
# File ini berisi pembuat Excel + pengolah pilihan unduhan yang dipakai kedua halaman itu.
#
# Format Excel = BUKU ABSEN MANUAL (sama dengan contoh "data_absen_24_25.xlsx"):
#   - judul (baris 1) + periode (baris 2), tabel mulai baris 4
#   - kolom: No (S01, ...) | Nama Anak | L/P | tanggal 1..akhir bulan | S | I | A | Jumlah
#   - isi kotak: H / S / I / A, Minggu = "M", hari libur = "Libur"
#   - S biru, I hijau, A merah (tulisan putih); M & Libur pink tulisan merah tua
#   - S, I, A, Jumlah pakai RUMUS Excel (COUNTIF) -> ikut berubah kalau isi kotak dibetulkan di Excel
#   - di bawah tabel: keterangan libur bulan itu (dari Pengaturan > Hari Libur)
#
# Isi file yang diunduh:
#   1 kelas      + 1 Bulan    -> 1 sheet
#   1 kelas      + 1 Semester -> 6 sheet (1 per bulan)
#   Semua kelas  + 1 Bulan    -> 1 sheet per kelas
#   Semua kelas  + 1 Semester -> 1 sheet per kelas, isinya 6 tabel bulan disusun ke bawah
# Yang ditulis hanya absen berstatus "Selesai" (draft dibiarkan kosong).
# =====================================================================
import calendar
import datetime

from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from master.models import Periode, Siswa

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


def isi_tabel(lembar, kelas, tahun, bulan, baris_awal=1):
    """
    ✏️ DIUBAH: menulis SATU tabel buku absen (1 kelas, 1 bulan) mulai dari baris_awal.
    Dibuat begini supaya beberapa tabel bisa disusun ke bawah dalam satu sheet.
    Hasil: nomor baris kosong pertama setelah tabel (untuk tabel berikutnya).
    """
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
    # 3) Hari libur yang menyentuh bulan ini -> set tanggal libur + daftar keterangannya
    daftar_libur = list(HariLibur.objects.filter(tanggal_mulai__lte=akhir, tanggal_selesai__gte=awal)
                        .order_by('tanggal_mulai'))
    libur = set()
    for l in daftar_libur:
        tgl = max(l.tanggal_mulai, awal)
        while tgl <= min(l.tanggal_selesai, akhir):
            libur.add(tgl)
            tgl += datetime.timedelta(days=1)

    # ---------- Judul & periode di atas tabel ----------
    hari_selesai = len({tgl for _, tgl in status})
    sel = lembar.cell(row=baris_awal, column=1, value=f'Rekap Kehadiran Kelas {kelas.nama} - SDN 007 Loa Janan')
    sel.font = Font(bold=True, size=12)
    lembar.cell(row=baris_awal + 1, column=1,
                value=f'Periode: {BULAN[bulan - 1]} {tahun} ({hari_selesai} hari absen selesai)')
    baris_kepala = baris_awal + 3                     # 1 baris kosong sebagai jarak

    # ---------- Baris judul kolom ----------
    kepala = ['No', 'Nama Anak', 'L/P'] + list(range(1, jumlah_hari + 1)) + ['S', 'I', 'A', 'Jumlah']
    kol_s = 3 + jumlah_hari + 1                       # nomor kolom "S"
    for kolom, nilai in enumerate(kepala, start=1):
        sel = lembar.cell(row=baris_kepala, column=kolom, value=nilai)
        sel.alignment, sel.border = TENGAH, BINGKAI
        if kolom in (kol_s, kol_s + 1, kol_s + 2):
            warnai(sel, nilai)

    # ---------- Satu baris per siswa ----------
    kol_awal, kol_akhir = get_column_letter(4), get_column_letter(3 + jumlah_hari)
    for nomor, siswa in enumerate(siswa_list, start=1):
        baris = baris_kepala + nomor
        isi = [f'S{nomor:02d}', siswa.nama_lengkap, (siswa.jenis_kelamin or '')[:1].upper()]
        for hari in range(1, jumlah_hari + 1):
            tgl = datetime.date(tahun, bulan, hari)
            if tgl.weekday() == 6:
                isi.append('M')
            elif tgl in libur:
                isi.append('Libur')
            else:
                isi.append(status.get((siswa.id, tgl), ''))   # kosong = belum diabsen / draft

        # Rumus S, I, A, Jumlah (ikut berubah kalau isi kotak diubah di Excel)
        rentang = f'{kol_awal}{baris}:{kol_akhir}{baris}'
        isi += [f'=COUNTIF({rentang},"{kode}")' for kode in ('S', 'I', 'A')]
        isi.append(f'=SUM({get_column_letter(kol_s)}{baris}:{get_column_letter(kol_s + 2)}{baris})')

        for kolom, nilai in enumerate(isi, start=1):
            sel = lembar.cell(row=baris, column=kolom, value=nilai)
            sel.border = BINGKAI
            if kolom != 2:                            # nama rata kiri, lainnya rata tengah
                sel.alignment = TENGAH
            warnai(sel, nilai)

    # ---------- Keterangan libur di bawah tabel ----------
    baris = baris_kepala + len(siswa_list) + 2        # 1 baris kosong setelah siswa terakhir
    for l in daftar_libur:
        mulai, selesai = max(l.tanggal_mulai, awal), min(l.tanggal_selesai, akhir)
        tanggal = f'{mulai.day}' if mulai == selesai else f'{mulai.day}-{selesai.day}'
        sel = lembar.cell(row=baris, column=2, value=f'Libur: {tanggal} {BULAN[bulan - 1]} - {l.keterangan}')
        sel.font = Font(italic=True, color='960000')
        baris += 1
    return baris


def atur_lebar(lembar):
    """Lebar kolom: No, Nama, L/P, 31 kolom tanggal, S/I/A, Jumlah."""
    lembar.column_dimensions['A'].width = 5
    lembar.column_dimensions['B'].width = 28
    lembar.column_dimensions['C'].width = 4
    for kolom in range(4, 4 + 31 + 3):
        lembar.column_dimensions[get_column_letter(kolom)].width = 4.5
    lembar.column_dimensions[get_column_letter(4 + 31 + 3)].width = 8


def nama_sheet(tahun, bulan):
    """(2026, 11) -> 'November 26' (sama dengan contoh buku absen)."""
    return f'{BULAN[bulan - 1]} {str(tahun)[2:]}'


def buat_file_excel(daftar_kelas, daftar_bulan, nama_file):
    """
    🆕 BARU: satu file Excel sesuai pilihan (lihat tabel di atas file ini).
    daftar_kelas = [kelas] atau semua kelas; daftar_bulan = [(tahun, bulan), ...]
    """
    buku = Workbook()
    buku.remove(buku.active)

    if len(daftar_kelas) == 1:
        # 1 kelas: 1 sheet per bulan
        for tahun, bulan in daftar_bulan:
            lembar = buku.create_sheet(nama_sheet(tahun, bulan))
            isi_tabel(lembar, daftar_kelas[0], tahun, bulan)
            atur_lebar(lembar)
            lembar.freeze_panes = 'D5'                # judul kolom & nama tetap terlihat saat digulir
    else:
        # Semua kelas: 1 sheet per kelas. Kalau lebih dari 1 bulan -> tabel disusun ke bawah
        for kelas in daftar_kelas:
            lembar = buku.create_sheet(f'Kelas {kelas.nama}')
            baris = 1
            for tahun, bulan in daftar_bulan:
                baris = isi_tabel(lembar, kelas, tahun, bulan, baris_awal=baris) + 2   # 2 baris jarak antar bulan
            atur_lebar(lembar)
            lembar.freeze_panes = 'D1' if len(daftar_bulan) > 1 else 'D5'

    jawaban = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    jawaban['Content-Disposition'] = f'attachment; filename="{nama_file}"'
    buku.save(jawaban)
    return jawaban


# ---------------------------------------------------------------------
# 🆕 BARU: PENGOLAH POP-UP "UNDUH EXCEL" (dipakai halaman rekap guru & admin)
# Nama isian diberi awalan "u_" supaya tidak bentrok dengan filter rekap di halaman itu.
#   u_kelas    : id kelas, atau "semua" (khusus admin)
#   u_semester : id periode
#   u_bulan    : "2026-11"
#   unduh      : "bulan" atau "semester"
# Hasil: (file Excel atau None, data untuk mengisi pop-up)
# ---------------------------------------------------------------------
def proses_unduh(request, daftar_kelas, boleh_semua, kelas_awal=None):
    hari_ini = timezone.localdate()
    semua_periode = list(Periode.objects.order_by('-tahun_ajaran', '-semester'))
    periode_aktif = next((p for p in semua_periode if p.aktif), semua_periode[0] if semua_periode else None)

    # Pilihan bulan tiap periode -> dikirim ke JavaScript, supaya dropdown Bulan langsung berganti
    data_bulan, kunci_ini = {}, hari_ini.strftime('%Y-%m')
    for p in semua_periode:
        data_bulan[str(p.pk)] = [{'nilai': f'{t}-{b:02d}', 'label': f'{BULAN[b - 1]} {t}'} for t, b in bulan_semester(p)]

    unduh = request.GET.get('unduh')
    if unduh in ('bulan', 'semester'):
        # --- Kelas yang diunduh ---
        pilihan = request.GET.get('u_kelas', '')
        if boleh_semua and pilihan == 'semua':
            kelas_unduh, label_kelas = list(daftar_kelas), 'SemuaKelas'
        else:
            kelas = next((k for k in daftar_kelas if str(k.pk) == pilihan), None)
            kelas_unduh, label_kelas = ([kelas], kelas.nama.replace(' ', '')) if kelas else ([], '')
        # --- Periode & bulan ---
        periode = next((p for p in semua_periode if str(p.pk) == request.GET.get('u_semester')), periode_aktif)
        daftar_bulan = bulan_semester(periode) if periode else []

        if kelas_unduh and daftar_bulan:
            if unduh == 'semester':
                nama_file = (f'Absensi_{label_kelas}_Semester{periode.semester}_'
                             f'{periode.tahun_ajaran.replace("/", "-")}.xlsx')
                return buat_file_excel(kelas_unduh, daftar_bulan, nama_file), {}
            sah = {f'{t}-{b:02d}' for t, b in daftar_bulan}
            if request.GET.get('u_bulan') in sah:
                tahun, bulan = map(int, request.GET['u_bulan'].split('-'))
                nama_file = f'Absensi_{label_kelas}_{BULAN[bulan - 1]}_{tahun}.xlsx'
                return buat_file_excel(kelas_unduh, [(tahun, bulan)], nama_file), {}

    # --- Nilai awal pop-up ---
    bulan_awal = ''
    if periode_aktif:
        kunci = [b['nilai'] for b in data_bulan.get(str(periode_aktif.pk), [])]
        bulan_awal = kunci_ini if kunci_ini in kunci else (kunci[0] if kunci else '')
    return None, {
        'unduh_kelas': daftar_kelas,
        'unduh_boleh_semua': boleh_semua,
        'unduh_kelas_awal': str(kelas_awal.pk) if kelas_awal else ('semua' if boleh_semua else ''),
        'unduh_periode': semua_periode,
        'unduh_periode_awal': periode_aktif,
        'unduh_bulan_awal': bulan_awal,
        'unduh_data_bulan': data_bulan,
    }
