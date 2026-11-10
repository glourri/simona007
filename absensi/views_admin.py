# =====================================================================
# 🆕 BARU (Kajol) - Halaman absensi sisi ADMIN
#   1. monitoring_kehadiran : pantau semua kelas per BULAN / per SEMESTER
#   2. rekap_kehadiran      : rekap rentang tanggal bebas (Dari - Sampai) + Excel
#   3. detail_absensi       : lihat isi satu pertemuan (hanya baca, admin tidak mengubah)
#
# Aturan hitung (sama dengan sisi guru):
#   - Yang dihitung HANYA absen berstatus "Selesai" (draft belum dihitung).
#   - % hadir = Hadir / (Hadir + Sakit + Izin + Alpa) x 100   <- RUMUS SEMENTARA,
#     tunggu jawaban Mba Anjar. Kalau berubah, cukup ubah fungsi hitung_persen() di bawah.
# =====================================================================
from datetime import date, datetime, timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from master.models import Kelas, Periode, Siswa

from .models import KehadiranSiswa, SesiAbsensi

NAMA_BULAN = ['', 'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli',
              'Agustus', 'September', 'Oktober', 'November', 'Desember']


# ---------------------------------------------------------------------
# FUNGSI BANTU (dipakai ketiga halaman)
# ---------------------------------------------------------------------
def hitung_huruf(kehadiran_qs):
    """Hitung jumlah H, S, I, A dari kumpulan data kehadiran. Hasil: {'H': 10, 'S': 1, ...}"""
    return kehadiran_qs.aggregate(
        H=Count('id', filter=Q(status='H')),
        S=Count('id', filter=Q(status='S')),
        I=Count('id', filter=Q(status='I')),
        A=Count('id', filter=Q(status='A')),
    )


def hitung_persen(h, s, i, a):
    """RUMUS SEMENTARA: Hadir / semua catatan x 100. None = belum ada data."""
    total = h + s + i + a
    if total == 0:
        return None
    return round(h / total * 100, 1)


def warna_persen(persen):
    """Warna bar: hijau (>= 90), kuning (>= 75), merah (< 75), abu-abu (belum ada data)."""
    if persen is None:
        return 'kosong'
    if persen >= 90:
        return 'baik'
    if persen >= 75:
        return 'sedang'
    return 'kurang'


def susun_kartu(jumlah):
    """Data untuk 4 kartu Hadir / Sakit / Izin / Alpa di atas halaman."""
    return [
        {'kode': 'hadir', 'label': 'Hadir', 'ikon': 'check-lg', 'jumlah': jumlah['H']},
        {'kode': 'sakit', 'label': 'Sakit', 'ikon': 'heart', 'jumlah': jumlah['S']},
        {'kode': 'izin', 'label': 'Izin', 'ikon': 'info-circle', 'jumlah': jumlah['I']},
        {'kode': 'alpa', 'label': 'Alpa', 'ikon': 'x-lg', 'jumlah': jumlah['A']},
    ]


def rekap_per_siswa(sesi_selesai, daftar_kelas):
    """
    Satu baris per siswa: H, S, I, A dan % hadir.
    Siswa yang belum punya catatan tetap muncul (angka 0, persen "–"),
    supaya admin tahu siswa itu memang belum pernah diabsen.
    """
    angka = {
        b['siswa']: b
        for b in KehadiranSiswa.objects.filter(sesi__in=sesi_selesai)
        .values('siswa')
        .annotate(
            H=Count('id', filter=Q(status='H')),
            S=Count('id', filter=Q(status='S')),
            I=Count('id', filter=Q(status='I')),
            A=Count('id', filter=Q(status='A')),
        )
    }
    # Siswa aktif di kelas terpilih + siswa yang punya catatan (misal sudah pindah kelas)
    siswa_qs = (
        Siswa.objects.filter(Q(kelas__in=daftar_kelas, aktif=True) | Q(id__in=angka.keys()))
        .select_related('kelas')
        .order_by('kelas__nama', 'nama_lengkap')
    )
    baris = []
    for siswa in siswa_qs:
        a = angka.get(siswa.id, {'H': 0, 'S': 0, 'I': 0, 'A': 0})
        persen = hitung_persen(a['H'], a['S'], a['I'], a['A'])
        baris.append({
            'siswa': siswa,
            'H': a['H'], 'S': a['S'], 'I': a['I'], 'A': a['A'],
            'persen': persen,
            'warna': warna_persen(persen),
        })
    return baris


def riwayat_pertemuan(sesi_qs):
    """Daftar pertemuan (Selesai dan Draft) beserta jumlah H/S/I/A, terbaru di atas."""
    return (
        sesi_qs.select_related('kelas')
        .annotate(
            jml_h=Count('kehadiran', filter=Q(kehadiran__status='H')),
            jml_s=Count('kehadiran', filter=Q(kehadiran__status='S')),
            jml_i=Count('kehadiran', filter=Q(kehadiran__status='I')),
            jml_a=Count('kehadiran', filter=Q(kehadiran__status='A')),
        )
        .order_by('-tanggal', 'kelas__nama')
    )


def persen_per_kelas(sesi_selesai, daftar_kelas):
    """% hadir tiap kelas, untuk grafik batang. Hasil: list of {'kelas', 'persen'}."""
    angka = {
        b['sesi__kelas']: b
        for b in KehadiranSiswa.objects.filter(sesi__in=sesi_selesai)
        .values('sesi__kelas')
        .annotate(
            H=Count('id', filter=Q(status='H')),
            S=Count('id', filter=Q(status='S')),
            I=Count('id', filter=Q(status='I')),
            A=Count('id', filter=Q(status='A')),
        )
    }
    hasil = []
    for k in daftar_kelas:
        a = angka.get(k.id)
        hasil.append({'kelas': k, 'persen': hitung_persen(a['H'], a['S'], a['I'], a['A']) if a else None})
    return hasil


def baca_tanggal(teks, cadangan):
    """Ubah teks '2026-11-10' jadi tanggal. Kalau kosong/salah, pakai cadangan."""
    try:
        return datetime.strptime(teks, '%Y-%m-%d').date()
    except (TypeError, ValueError):
        return cadangan


def rentang_semester(periode):
    """Semester 1 = Juli-Desember tahun pertama, Semester 2 = Januari-Juni tahun kedua."""
    tahun_awal = int(periode.tahun_ajaran[:4])
    if periode.semester == 1:
        return date(tahun_awal, 7, 1), date(tahun_awal, 12, 31)
    return date(tahun_awal + 1, 1, 1), date(tahun_awal + 1, 6, 30)


def tanggal_indo(tgl):
    return f'{tgl.day} {NAMA_BULAN[tgl.month]} {tgl.year}'


def unduh_excel(judul, keterangan, baris, nama_file):
    """Buat file Excel rekap per siswa (header hijau toska seperti tampilan web)."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Rekap Kehadiran'
    ws.append([judul])
    ws.append([keterangan])
    ws.append(['Dihitung dari absen berstatus Selesai. % Hadir = Hadir / (H+S+I+A) x 100'])
    ws.append([])
    ws['A1'].font = Font(bold=True, size=14)
    ws['A3'].font = Font(italic=True, size=9, color='6B7B76')

    kepala = ['No', 'Nama Siswa', 'NIS', 'Kelas', 'Hadir', 'Sakit', 'Izin', 'Alpa', '% Hadir']
    ws.append(kepala)
    for sel in ws[5]:
        sel.font = Font(bold=True, color='FFFFFF')
        sel.fill = PatternFill('solid', fgColor='0F766E')
        sel.alignment = Alignment(horizontal='center')

    for no, b in enumerate(baris, start=1):
        ws.append([
            no, b['siswa'].nama_lengkap, b['siswa'].nis, b['siswa'].kelas.nama,
            b['H'], b['S'], b['I'], b['A'],
            b['persen'] if b['persen'] is not None else '-',
        ])

    for kolom, lebar in zip('ABCDEFGHI', [5, 32, 14, 8, 8, 8, 8, 8, 10]):
        ws.column_dimensions[kolom].width = lebar

    respon = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    respon['Content-Disposition'] = f'attachment; filename="{nama_file}"'
    wb.save(respon)
    return respon


# ---------------------------------------------------------------------
# 1. MONITORING KEHADIRAN
# ---------------------------------------------------------------------
@login_required
def monitoring_kehadiran(request):
    if request.user.peran != 'admin':
        return redirect('dashboard_guru')

    hari_ini = timezone.localdate()
    semua_kelas = list(Kelas.objects.order_by('nama'))
    semua_periode = list(Periode.objects.order_by('-tahun_ajaran', '-semester'))

    # --- Filter Semester (default: semester yang aktif) ---
    periode = next((p for p in semua_periode if str(p.id) == request.GET.get('semester')), None)
    if periode is None:
        periode = next((p for p in semua_periode if p.aktif), semua_periode[0] if semua_periode else None)

    # --- Filter Kelas (kosong = semua kelas) ---
    kelas = next((k for k in semua_kelas if str(k.id) == request.GET.get('kelas')), None)

    sesi_periode = SesiAbsensi.objects.filter(periode=periode) if periode else SesiAbsensi.objects.none()

    # --- Filter Periode: "Seluruh semester" atau bulan yang ADA datanya ---
    # Pilihan bulan diambil dari data asli, jadi admin tidak memilih bulan yang pasti kosong.
    kunci_bulan_ini = hari_ini.strftime('%Y-%m')
    pilihan_periode = [{'nilai': 'semester', 'label': 'Seluruh semester'}]
    for tgl in sesi_periode.dates('tanggal', 'month', order='DESC'):
        kunci = tgl.strftime('%Y-%m')
        label = f'{NAMA_BULAN[tgl.month]} {tgl.year}'
        if kunci == kunci_bulan_ini:
            label = f'Bulan ini ({label})'
        pilihan_periode.append({'nilai': kunci, 'label': label})

    nilai_sah = [p['nilai'] for p in pilihan_periode]
    periode_dipilih = request.GET.get('periode')
    if periode_dipilih not in nilai_sah:
        periode_dipilih = kunci_bulan_ini if kunci_bulan_ini in nilai_sah else 'semester'

    if periode_dipilih != 'semester':
        tahun, bulan = map(int, periode_dipilih.split('-'))
        sesi_periode = sesi_periode.filter(tanggal__year=tahun, tanggal__month=bulan)
    label_periode = next(p['label'] for p in pilihan_periode if p['nilai'] == periode_dipilih)

    # Grafik selalu membandingkan SEMUA kelas; tabel mengikuti filter kelas
    selesai_semua = sesi_periode.filter(status=SesiAbsensi.Status.SELESAI)
    sesi_tampil = sesi_periode.filter(kelas=kelas) if kelas else sesi_periode
    selesai_tampil = sesi_tampil.filter(status=SesiAbsensi.Status.SELESAI)

    jumlah = hitung_huruf(KehadiranSiswa.objects.filter(sesi__in=selesai_tampil))
    baris = rekap_per_siswa(selesai_tampil, [kelas] if kelas else semua_kelas)

    # --- Unduh Excel (isi = tabel Rekap per Siswa sesuai filter) ---
    if request.GET.get('unduh') == 'excel':
        nama_kelas = f'Kelas {kelas.nama}' if kelas else 'Semua kelas'
        semester_teks = f'{periode.get_semester_display()} {periode.tahun_ajaran}' if periode else '-'
        return unduh_excel(
            'Rekap Kehadiran Siswa - SDN 007 Loa Janan',
            f'{nama_kelas} · {label_periode} · {semester_teks}',
            baris,
            f'Monitoring_Kehadiran_{(kelas.nama if kelas else "Semua")}_{periode_dipilih}.xlsx'.replace(' ', '_'),
        )

    # --- Grafik + Kelas yang Perlu Perhatian (persen terendah) ---
    per_kelas = persen_per_kelas(selesai_semua, semua_kelas)
    ada_data = [p for p in per_kelas if p['persen'] is not None]
    terendah = min(ada_data, key=lambda p: p['persen']) if ada_data else None

    parameter = request.GET.copy()
    parameter['unduh'] = 'excel'
    parameter_perhatian = request.GET.copy()
    parameter_perhatian.pop('unduh', None)
    if terendah:
        parameter_perhatian['kelas'] = str(terendah['kelas'].id)

    return render(request, 'absensi/monitoring_kehadiran.html', {
        'menu_aktif': 'monitoring_kehadiran',
        'semua_kelas': semua_kelas,
        'semua_periode': semua_periode,
        'kelas': kelas,
        'periode': periode,
        'pilihan_periode': pilihan_periode,
        'periode_dipilih': periode_dipilih,
        'label_periode': label_periode,
        'kartu': susun_kartu(jumlah),
        'baris': baris,
        'riwayat': riwayat_pertemuan(sesi_tampil),
        'terendah': terendah,
        'link_excel': '?' + parameter.urlencode(),
        'link_perhatian': '?' + parameter_perhatian.urlencode(),
        'data_grafik': {
            'label': [f'Kelas {p["kelas"].nama}' for p in per_kelas],
            'nilai': [p['persen'] for p in per_kelas],
            'sorot': [bool(kelas and p['kelas'].id == kelas.id) for p in per_kelas],
        },
    })


# ---------------------------------------------------------------------
# 2. REKAP KEHADIRAN (rentang tanggal bebas, seperti mutasi rekening)
# ---------------------------------------------------------------------
@login_required
def rekap_kehadiran(request):
    if request.user.peran != 'admin':
        return redirect('dashboard_guru')

    hari_ini = timezone.localdate()
    semua_kelas = list(Kelas.objects.order_by('nama'))
    kelas = next((k for k in semua_kelas if str(k.id) == request.GET.get('kelas')), None)

    # Default: tanggal 1 bulan ini sampai hari ini
    dari = baca_tanggal(request.GET.get('dari'), hari_ini.replace(day=1))
    sampai = baca_tanggal(request.GET.get('sampai'), hari_ini)
    if dari > sampai:  # kalau kebalik, ditukar otomatis
        dari, sampai = sampai, dari

    # Tombol cepat: Bulan ini / Bulan lalu / Semester ini (biar admin tidak ketik tanggal)
    akhir_bulan_lalu = hari_ini.replace(day=1) - timedelta(days=1)
    cepat = [
        {'label': 'Bulan ini', 'dari': hari_ini.replace(day=1), 'sampai': hari_ini},
        {'label': 'Bulan lalu', 'dari': akhir_bulan_lalu.replace(day=1), 'sampai': akhir_bulan_lalu},
    ]
    periode_aktif = Periode.objects.filter(aktif=True).first()
    if periode_aktif:
        awal_smt, akhir_smt = rentang_semester(periode_aktif)
        cepat.append({'label': 'Semester ini', 'dari': awal_smt, 'sampai': min(akhir_smt, hari_ini)})
    for c in cepat:
        c['aktif'] = (c['dari'] == dari and c['sampai'] == sampai)

    sesi_tampil = SesiAbsensi.objects.filter(tanggal__range=(dari, sampai))
    if kelas:
        sesi_tampil = sesi_tampil.filter(kelas=kelas)
    selesai_tampil = sesi_tampil.filter(status=SesiAbsensi.Status.SELESAI)

    jumlah = hitung_huruf(KehadiranSiswa.objects.filter(sesi__in=selesai_tampil))
    baris = rekap_per_siswa(selesai_tampil, [kelas] if kelas else semua_kelas)
    label_rentang = f'{tanggal_indo(dari)} – {tanggal_indo(sampai)}'

    if request.GET.get('unduh') == 'excel':
        nama_kelas = f'Kelas {kelas.nama}' if kelas else 'Semua kelas'
        return unduh_excel(
            'Rekap Kehadiran Siswa - SDN 007 Loa Janan',
            f'{nama_kelas} · {label_rentang}',
            baris,
            f'Rekap_Kehadiran_{(kelas.nama if kelas else "Semua")}_{dari:%Y%m%d}-{sampai:%Y%m%d}.xlsx'.replace(' ', '_'),
        )

    parameter = request.GET.copy()
    parameter['dari'] = dari.isoformat()
    parameter['sampai'] = sampai.isoformat()
    parameter['unduh'] = 'excel'

    return render(request, 'absensi/rekap_kehadiran.html', {
        'menu_aktif': 'rekap_kehadiran',
        'semua_kelas': semua_kelas,
        'kelas': kelas,
        'dari': dari,
        'sampai': sampai,
        'hari_ini': hari_ini,
        'cepat': cepat,
        'label_rentang': label_rentang,
        'kartu': susun_kartu(jumlah),
        'baris': baris,
        'riwayat': riwayat_pertemuan(sesi_tampil),
        'link_excel': '?' + parameter.urlencode(),
    })


# ---------------------------------------------------------------------
# 3. DETAIL SATU PERTEMUAN (hanya baca)
# ---------------------------------------------------------------------
@login_required
def detail_absensi(request, pk):
    if request.user.peran != 'admin':
        return redirect('dashboard_guru')

    sesi = get_object_or_404(SesiAbsensi.objects.select_related('kelas', 'periode', 'diisi_oleh'), pk=pk)
    daftar = sesi.kehadiran.select_related('siswa').order_by('siswa__nama_lengkap')
    jumlah = hitung_huruf(sesi.kehadiran.all())

    # Tombol Kembali: balik ke halaman asal (monitoring/rekap dengan filternya), kalau aman
    kembali = request.GET.get('kembali', '')
    if not url_has_allowed_host_and_scheme(kembali, allowed_hosts={request.get_host()}):
        kembali = reverse('monitoring_kehadiran')

    return render(request, 'absensi/detail_absensi.html', {
        'menu_aktif': 'monitoring_kehadiran',
        'sesi': sesi,
        'daftar': daftar,
        'kartu': susun_kartu(jumlah),
        'persen': hitung_persen(jumlah['H'], jumlah['S'], jumlah['I'], jumlah['A']),
        'belum_diisi': daftar.filter(status='').count(),
        'kembali': kembali,
    })