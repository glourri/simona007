# =====================================================================
# ✏️ DIUBAH (Kajol) - Dashboard Admin, disesuaikan lagi dengan Figma
#
# Isi dashboard:
#   - 4 kartu angka   : total siswa, total guru, kehadiran hari ini, nilai (punya Lulu)
#   - Tren Kehadiran  : 6 BULAN TERAKHIR (seperti Figma "selama 6 bulan"),
#                       jadi grafik selalu berisi data terbaru
#   - Kehadiran per Kelas : persen hadir tiap kelas HARI INI
#   - Status Input Guru   : wali kelas mana yang sudah / belum absen hari ini
#   - Perlu Perhatian     : 3 siswa dengan alpa terbanyak (6 bulan terakhir)
#   - ?unduh=excel        : rekap semua kelas bulan ini
#
# Rumus & fungsi hitung DIPAKAI ULANG dari absensi/views_admin.py,
# jadi kalau rumus persen berubah, dashboard ikut berubah otomatis.
# =====================================================================
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import redirect, render
from django.utils import timezone

from absensi.models import KehadiranSiswa, SesiAbsensi
from absensi.views_admin import (
    NAMA_BULAN, hitung_huruf, hitung_persen, persen_per_kelas, rekap_per_siswa, tanggal_indo, unduh_excel,
)
from master.models import Kelas, Siswa

BULAN_PENDEK = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des']


def persen_dari_sesi(sesi_qs):
    """% hadir dari sekumpulan sesi. None kalau belum ada catatan."""
    j = hitung_huruf(KehadiranSiswa.objects.filter(sesi__in=sesi_qs))
    return hitung_persen(j['H'], j['S'], j['I'], j['A'])


def mundur_bulan(tahun, bulan, n):
    """Bulan ke-n sebelum (tahun, bulan). Contoh: (2026, 2) mundur 3 -> (2025, 11)."""
    urutan = tahun * 12 + (bulan - 1) - n
    return urutan // 12, urutan % 12 + 1


@login_required
def dashboard_admin(request):
    if request.user.peran != 'admin':
        return redirect('dashboard_guru')

    hari_ini = timezone.localdate()
    jam = timezone.localtime().hour
    salam = 'Selamat pagi' if jam < 11 else 'Selamat siang' if jam < 15 else 'Selamat sore' if jam < 18 else 'Selamat malam'

    semua_kelas = list(Kelas.objects.select_related('wali_kelas').order_by('nama'))
    selesai = SesiAbsensi.objects.filter(status=SesiAbsensi.Status.SELESAI)

    # ---------- Tombol "Unduh Laporan": Excel semua kelas, tgl 1 bulan ini s/d hari ini ----------
    if request.GET.get('unduh') == 'excel':
        awal_bulan = hari_ini.replace(day=1)
        sesi_bulan_ini = selesai.filter(tanggal__range=(awal_bulan, hari_ini))
        return unduh_excel(
            'Rekap Kehadiran Siswa - SDN 007 Loa Janan',
            f'Semua kelas · {tanggal_indo(awal_bulan)} – {tanggal_indo(hari_ini)}',
            rekap_per_siswa(sesi_bulan_ini, semua_kelas),
            f'Rekap_Kehadiran_Sekolah_{hari_ini:%Y-%m}.xlsx',
        )

    # ---------- Kartu "Kehadiran Hari Ini" + selisih dengan hari sekolah sebelumnya ----------
    sesi_hari_ini = selesai.filter(tanggal=hari_ini)
    persen_hari_ini = persen_dari_sesi(sesi_hari_ini)
    selisih_kemarin, label_pembanding = None, ''
    tanggal_lalu = (selesai.filter(tanggal__lt=hari_ini).order_by('-tanggal')
                    .values_list('tanggal', flat=True).first())
    if persen_hari_ini is not None and tanggal_lalu:
        persen_lalu = persen_dari_sesi(selesai.filter(tanggal=tanggal_lalu))
        if persen_lalu is not None:
            selisih_kemarin = round(persen_hari_ini - persen_lalu, 1)
            selisih_hari = (hari_ini - tanggal_lalu).days
            label_pembanding = 'dari kemarin' if selisih_hari == 1 else f'dari {tanggal_lalu.day} {BULAN_PENDEK[tanggal_lalu.month]}'

    # ---------- Grafik batang: % hadir tiap kelas HARI INI ----------
    per_kelas = persen_per_kelas(sesi_hari_ini, semua_kelas)

    # ---------- Status Input Guru: status absen tiap kelas hari ini ----------
    status_hari_ini = dict(SesiAbsensi.objects.filter(tanggal=hari_ini).values_list('kelas_id', 'status'))
    status_guru = []
    for k in semua_kelas:
        status_guru.append({
            'kelas': k,
            'guru': k.wali_kelas,
            'status': status_hari_ini.get(k.id, 'belum'),  # 'selesai' / 'draft' / 'belum'
        })
    jumlah_kelas_selesai = sum(1 for s in status_guru if s['status'] == 'selesai')

    # ---------- Tren 6 bulan terakhir (bulan ini paling kanan) ----------
    tren_label, tren_nilai = [], []
    for n in range(5, -1, -1):
        tahun, bulan = mundur_bulan(hari_ini.year, hari_ini.month, n)
        tren_label.append(BULAN_PENDEK[bulan])
        tren_nilai.append(persen_dari_sesi(selesai.filter(tanggal__year=tahun, tanggal__month=bulan)))
    tahun_awal, bulan_awal = mundur_bulan(hari_ini.year, hari_ini.month, 5)
    label_tren = f'{NAMA_BULAN[bulan_awal]} {tahun_awal} – {NAMA_BULAN[hari_ini.month]} {hari_ini.year}'
    if tahun_awal == hari_ini.year:
        label_tren = f'{NAMA_BULAN[bulan_awal]} – {NAMA_BULAN[hari_ini.month]} {hari_ini.year}'

    ada_tren = [(lbl, nilai) for lbl, nilai in zip(tren_label, tren_nilai) if nilai is not None]
    tren_akhir = ada_tren[-1][1] if ada_tren else None
    tren_selisih, tren_awal_label = None, ''
    if len(ada_tren) >= 2:
        tren_selisih = round(ada_tren[-1][1] - ada_tren[0][1], 1)
        tren_awal_label = ada_tren[0][0]

    # ---------- Perlu Perhatian: 3 siswa alpa terbanyak, 6 bulan terakhir ----------
    awal_tren = hari_ini.replace(year=tahun_awal, month=bulan_awal, day=1)
    perhatian = (
        KehadiranSiswa.objects.filter(sesi__in=selesai.filter(tanggal__gte=awal_tren), status='A')
        .values('siswa__nama_lengkap', 'siswa__kelas__nama')
        .annotate(jumlah_alpa=Count('id'))
        .order_by('-jumlah_alpa', 'siswa__nama_lengkap')[:3]
    )

    return render(request, 'beranda/dashboard_admin.html', {
        'menu_aktif': 'dashboard',
        'salam': salam,
        'hari_ini': hari_ini,
        'total_siswa': Siswa.objects.filter(aktif=True).count(),
        'total_kelas': len(semua_kelas),
        'total_guru': get_user_model().objects.filter(peran='guru', is_active=True).count(),
        'persen_hari_ini': persen_hari_ini,
        'selisih_kemarin': selisih_kemarin,
        'label_pembanding': label_pembanding,
        'status_guru': status_guru,
        'jumlah_kelas_selesai': jumlah_kelas_selesai,
        'ada_data_kelas': any(p['persen'] is not None for p in per_kelas),
        'label_tren': label_tren,
        'tren_akhir': tren_akhir,
        'tren_selisih': tren_selisih,
        'tren_awal_label': tren_awal_label,
        'perhatian': perhatian,
        # Data grafik dikirim ke JavaScript lewat json_script
        'data_tren': {'label': tren_label, 'nilai': tren_nilai},
        'data_kelas': {
            'label': [f'Kelas {p["kelas"].nama}' for p in per_kelas],
            'nilai': [p['persen'] for p in per_kelas],
        },
    })