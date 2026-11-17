# =====================================================================
# 🆕 BARU (Kajol) - Halaman absensi sisi ADMIN
# ✏️ DIUBAH (Revisi Tahap 4): pembagian tugas tiap halaman
#   - Dashboard admin (beranda/views.py) : yang perlu DIURUS -> status absen hari ini,
#                                          kelas perlu diperhatikan, 10 siswa perlu diperhatikan
#   1. monitoring_kehadiran : GRAFIK -> tren 6 bulan + perbandingan kehadiran per kelas + pola per hari
#   2. rekap_kehadiran      : DATA LENGKAP (tabel semua siswa + riwayat per pertemuan)
#   3. detail_absensi       : lihat isi satu pertemuan (hanya baca, admin tidak mengubah)
#   Unduhan Excel ada di tombol "Unduh Excel" halaman Rekap Kehadiran (menu Laporan dihapus).
#
# Aturan hitung (sama dengan sisi guru):
#   - Yang dihitung HANYA absen berstatus "Selesai" (draft belum dihitung).
#   - % hadir = Hadir / (Hadir + Sakit + Izin + Alpa) x 100
#     = jumlah hari hadir / jumlah hari efektif (✅ sudah dikonfirmasi Mba Anjar)
# =====================================================================
from datetime import datetime

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from master.models import Kelas, Periode, Siswa

from .laporan import proses_unduh
from .models import KehadiranSiswa, SesiAbsensi

NAMA_BULAN = ['', 'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli',
              'Agustus', 'September', 'Oktober', 'November', 'Desember']
BULAN_PENDEK = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des']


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
    """Hadir / (H+S+I+A) x 100 = hari hadir / hari efektif. None = belum ada data."""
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


def tanggal_indo(tgl):
    return f'{tgl.day} {NAMA_BULAN[tgl.month]} {tgl.year}'


def rentang_pendek(dari, sampai):
    """🆕 BARU: (1 Nov 2026, 12 Nov 2026) -> '1–12 November 2026' (untuk judul pop-up)."""
    if dari.year == sampai.year and dari.month == sampai.month:
        return f'{dari.day}–{sampai.day} {NAMA_BULAN[sampai.month]} {sampai.year}'
    return f'{tanggal_indo(dari)} – {tanggal_indo(sampai)}'


def persen_dari_sesi(sesi_qs):
    """✏️ DIPINDAH dari beranda/views.py: % hadir dari sekumpulan sesi. None kalau belum ada catatan."""
    j = hitung_huruf(KehadiranSiswa.objects.filter(sesi__in=sesi_qs))
    return hitung_persen(j['H'], j['S'], j['I'], j['A'])


def mundur_bulan(tahun, bulan, n):
    """✏️ DIPINDAH dari beranda/views.py: bulan ke-n sebelum (tahun, bulan). (2026, 2) mundur 3 -> (2025, 11)."""
    urutan = tahun * 12 + (bulan - 1) - n
    return urutan // 12, urutan % 12 + 1


def tren_6_bulan(sesi_selesai, hari_ini):
    """
    ✏️ DIPINDAH dari dashboard admin: % hadir tiap bulan, 6 bulan terakhir (bulan ini paling kanan).
    Hasil: label grafik, nilai grafik, dan teks rentang mis. 'Juni – November 2026'.
    """
    label, nilai = [], []
    for n in range(5, -1, -1):
        tahun, bulan = mundur_bulan(hari_ini.year, hari_ini.month, n)
        label.append(BULAN_PENDEK[bulan])
        nilai.append(persen_dari_sesi(sesi_selesai.filter(tanggal__year=tahun, tanggal__month=bulan)))
    tahun_awal, bulan_awal = mundur_bulan(hari_ini.year, hari_ini.month, 5)
    if tahun_awal == hari_ini.year:
        rentang = f'{NAMA_BULAN[bulan_awal]} – {NAMA_BULAN[hari_ini.month]} {hari_ini.year}'
    else:
        rentang = f'{NAMA_BULAN[bulan_awal]} {tahun_awal} – {NAMA_BULAN[hari_ini.month]} {hari_ini.year}'
    return label, nilai, rentang


# Nama hari versi Django: __week_day 1 = Minggu, 2 = Senin, ..., 7 = Sabtu
NAMA_HARI_DJANGO = {2: 'Senin', 3: 'Selasa', 4: 'Rabu', 5: 'Kamis', 6: 'Jumat', 7: 'Sabtu', 1: 'Minggu'}


def pola_per_hari(sesi_selesai):
    """
    🆕 BARU (Revisi Tahap 4): % hadir per nama hari (Senin, Selasa, ...).
    Gunanya: melihat hari apa siswa paling sering tidak masuk (mis. Sabtu).
    Hari yang tidak pernah ada absennya tidak ditampilkan (otomatis 5 atau 6 hari sekolah).
    Hasil: list of {'hari': 'Senin', 'persen': 92.5}, urut Senin -> Minggu.
    """
    angka = {
        b['sesi__tanggal__week_day']: b
        for b in KehadiranSiswa.objects.filter(sesi__in=sesi_selesai)
        .values('sesi__tanggal__week_day')
        .annotate(
            H=Count('id', filter=Q(status='H')),
            S=Count('id', filter=Q(status='S')),
            I=Count('id', filter=Q(status='I')),
            A=Count('id', filter=Q(status='A')),
        )
    }
    hasil = []
    for nomor, nama in NAMA_HARI_DJANGO.items():
        a = angka.get(nomor)
        persen = hitung_persen(a['H'], a['S'], a['I'], a['A']) if a else None
        if persen is not None:
            hasil.append({'hari': nama, 'persen': persen})
    return hasil


SINGKATAN_STATUS = {'S': 'Sakit', 'I': 'Izin', 'A': 'Alpa'}


def tanggal_tidak_hadir(sesi_selesai):
    """
    🆕 BARU (Revisi Tahap 4): tanggal-tanggal tiap siswa TIDAK hadir (Sakit/Izin/Alpa),
    dipakai pop-up "riwayat per siswa" di halaman Rekap Kehadiran.
    Hasil: {'12': [{'tanggal': 'Senin, 3 November 2026', 'status': 'Alpa', 'kode': 'A'}, ...], ...}
    (kunci = id siswa dalam bentuk teks, supaya bisa dibaca JavaScript)
    """
    hasil = {}
    data = (KehadiranSiswa.objects.filter(sesi__in=sesi_selesai, status__in=['S', 'I', 'A'])
            .select_related('sesi').order_by('sesi__tanggal'))
    for k in data:
        tgl = k.sesi.tanggal
        hasil.setdefault(str(k.siswa_id), []).append({
            'tanggal': f'{NAMA_HARI_DJANGO[tgl.isoweekday() % 7 + 1]}, {tanggal_indo(tgl)}',
            'status': SINGKATAN_STATUS[k.status],
            'kode': k.status,
        })
    return hasil


def top_jarang_masuk(baris, jumlah=10):
    """
    🆕 BARU (Revisi): Top 10 siswa yang paling jarang masuk.
    Urutan: Alpa terbanyak dulu (bolos = yang perlu ditindaklanjuti),
    kalau alpanya sama -> yang total tidak hadirnya (S+I+A) lebih banyak di atas.
    Siswa yang selalu hadir tidak ikut ditampilkan.
    """
    tidak_hadir = [b for b in baris if b['S'] + b['I'] + b['A'] > 0]
    tidak_hadir.sort(key=lambda b: (-b['A'], -(b['S'] + b['I'] + b['A']), b['siswa'].nama_lengkap))
    return tidak_hadir[:jumlah]


def pilihan_kelas(request, semua_kelas):
    """Kelas yang dipilih di filter (None = semua kelas)."""
    return next((k for k in semua_kelas if str(k.id) == request.GET.get('kelas')), None)


# ---------------------------------------------------------------------
# 1. MONITORING KEHADIRAN (grafik)
# ✏️ DIUBAH (Revisi Tahap 4): isinya 2 grafik saja
#   - Tren Kehadiran 6 bulan (dipindah dari dashboard), ikut filter Kelas
#   - Perbandingan Kehadiran Kelas, ikut filter Periode (🆕 ada pilihan "Hari ini")
#   - 🆕 Pola Kehadiran per Hari (Senin-Sabtu), ikut filter Kelas & Periode
#   Kelas perlu diperhatikan & 10 siswa perlu diperhatikan DIPINDAH ke dashboard admin.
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
    kelas = pilihan_kelas(request, semua_kelas)

    sesi_periode = SesiAbsensi.objects.filter(periode=periode) if periode else SesiAbsensi.objects.none()

    # --- Filter Periode: "Hari ini" (🆕, hanya di semester aktif), "Seluruh semester", atau bulan yang ADA datanya ---
    kunci_bulan_ini = hari_ini.strftime('%Y-%m')
    pilihan_periode = []
    if periode and periode.aktif:
        pilihan_periode.append({'nilai': 'hari-ini', 'label': f'Hari ini ({tanggal_indo(hari_ini)})'})
    pilihan_periode.append({'nilai': 'semester', 'label': 'Seluruh semester'})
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

    if periode_dipilih == 'hari-ini':
        sesi_periode = sesi_periode.filter(tanggal=hari_ini)
    elif periode_dipilih != 'semester':
        tahun, bulan = map(int, periode_dipilih.split('-'))
        sesi_periode = sesi_periode.filter(tanggal__year=tahun, tanggal__month=bulan)
    label_periode = next(p['label'] for p in pilihan_periode if p['nilai'] == periode_dipilih)

    # --- Grafik batang: % hadir SEMUA kelas di periode terpilih (kelas terfilter diberi warna lebih tua) ---
    per_kelas = persen_per_kelas(sesi_periode.filter(status=SesiAbsensi.Status.SELESAI), semua_kelas)
    jumlah_ada_data = sum(1 for p in per_kelas if p['persen'] is not None)

    # --- 🆕 Grafik pola per hari: ikut filter Kelas DAN Periode ---
    selesai_tampil = sesi_periode.filter(status=SesiAbsensi.Status.SELESAI)
    if kelas:
        selesai_tampil = selesai_tampil.filter(kelas=kelas)
    pola = pola_per_hari(selesai_tampil)
    terendah_hari = min(pola, key=lambda p: p['persen']) if len(pola) >= 2 else None

    # --- Grafik garis: tren 6 bulan terakhir (semua kelas, atau kelas yang difilter) ---
    selesai = SesiAbsensi.objects.filter(status=SesiAbsensi.Status.SELESAI)
    if kelas:
        selesai = selesai.filter(kelas=kelas)
    tren_label, tren_nilai, rentang_tren = tren_6_bulan(selesai, hari_ini)
    ada_tren = [v for v in tren_nilai if v is not None]

    return render(request, 'absensi/monitoring_kehadiran.html', {
        'menu_aktif': 'monitoring_kehadiran',
        'semua_kelas': semua_kelas,
        'semua_periode': semua_periode,
        'kelas': kelas,
        'periode': periode,
        'pilihan_periode': pilihan_periode,
        'periode_dipilih': periode_dipilih,
        'label_periode': label_periode,
        'jumlah_ada_data': jumlah_ada_data,
        'jumlah_kelas': len(semua_kelas),
        'rentang_tren': rentang_tren,
        'tren_akhir': ada_tren[-1] if ada_tren else None,
        'data_grafik': {
            'label': [f'Kelas {p["kelas"].nama}' for p in per_kelas],
            'nilai': [p['persen'] for p in per_kelas],
            'sorot': [bool(kelas and p['kelas'].id == kelas.id) for p in per_kelas],
        },
        'data_tren': {'label': tren_label, 'nilai': tren_nilai},
        # 🆕 Pola per hari
        'ada_pola': bool(pola),
        'terendah_hari': terendah_hari,
        'data_pola': {
            'label': [p['hari'] for p in pola],
            'nilai': [p['persen'] for p in pola],
            'sorot': [bool(terendah_hari and p['hari'] == terendah_hari['hari']) for p in pola],
        },
    })


# ---------------------------------------------------------------------
# 2. REKAP KEHADIRAN (data lengkap, rentang tanggal bebas)
# ---------------------------------------------------------------------
@login_required
def rekap_kehadiran(request):
    if request.user.peran != 'admin':
        return redirect('dashboard_guru')

    hari_ini = timezone.localdate()
    semua_kelas = list(Kelas.objects.order_by('nama'))
    kelas = pilihan_kelas(request, semua_kelas)

    # 🆕 BARU (Revisi bimbingan): tombol "Unduh Excel" (pengganti menu Laporan). Admin boleh "Semua kelas".
    file_excel, data_unduh = proses_unduh(request, semua_kelas, boleh_semua=True, kelas_awal=kelas)
    if file_excel:
        return file_excel

    # Default: tanggal 1 bulan ini sampai hari ini
    dari = baca_tanggal(request.GET.get('dari'), hari_ini.replace(day=1))
    sampai = baca_tanggal(request.GET.get('sampai'), hari_ini)
    if dari > sampai:  # kalau kebalik, ditukar otomatis
        dari, sampai = sampai, dari

    sesi_tampil = SesiAbsensi.objects.filter(tanggal__range=(dari, sampai))
    if kelas:
        sesi_tampil = sesi_tampil.filter(kelas=kelas)
    selesai_tampil = sesi_tampil.filter(status=SesiAbsensi.Status.SELESAI)

    return render(request, 'absensi/rekap_kehadiran.html', {
        'menu_aktif': 'rekap_kehadiran',
        'semua_kelas': semua_kelas,
        'kelas': kelas,
        'dari': dari,
        'sampai': sampai,
        'hari_ini': hari_ini,
        'label_rentang': f'{tanggal_indo(dari)} – {tanggal_indo(sampai)}',
        'baris': rekap_per_siswa(selesai_tampil, [kelas] if kelas else semua_kelas),
        'riwayat': riwayat_pertemuan(sesi_tampil),
        **data_unduh,                                  # 🆕 isi pop-up Unduh Excel
        # 🆕 BARU (Revisi Tahap 4): isi pop-up "riwayat per siswa" (ikut rentang tanggal yang sama)
        'tidak_hadir': tanggal_tidak_hadir(selesai_tampil),
        'rentang_pendek': rentang_pendek(dari, sampai),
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

    # Tombol Kembali: balik ke halaman asal (rekap dengan filternya), kalau aman
    kembali = request.GET.get('kembali', '')
    if not url_has_allowed_host_and_scheme(kembali, allowed_hosts={request.get_host()}):
        kembali = reverse('rekap_kehadiran')

    return render(request, 'absensi/detail_absensi.html', {
        'menu_aktif': 'rekap_kehadiran',
        'sesi': sesi,
        'daftar': daftar,
        'jumlah': jumlah,
        'persen': hitung_persen(jumlah['H'], jumlah['S'], jumlah['I'], jumlah['A']),
        'belum_diisi': daftar.filter(status='').count(),
        'kembali': kembali,
    })
