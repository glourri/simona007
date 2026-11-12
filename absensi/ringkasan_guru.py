# =====================================================================
# 🆕 BARU (Kajol) - Data kehadiran untuk DASHBOARD GURU (wali kelas)
#
# Dipanggil dari akun/views.py -> dashboard_guru() (punya Lulu) cukup dengan 1 baris,
# supaya file Lulu hampir tidak berubah. Isinya:
#   1. Kartu "Isi Absensi Hari Ini" : status hari ini (Belum / Draft / Selesai / Libur)
#   2. Kartu "Kehadiran kelas Anda" : % hadir bulan ini + naik/turun dari bulan lalu
#                                     + ringkasan hari ini (15 hadir · 1 sakit)
#   3. Grafik "Tren Kehadiran"      : % hadir 6 bulan terakhir
# Rumus persen dipakai ulang dari absensi/views_admin.py (satu sumber rumus).
# =====================================================================
from django.urls import reverse
from django.utils import timezone

from beranda.views import BULAN_PENDEK, mundur_bulan, persen_dari_sesi

from .models import SesiAbsensi
from .notifikasi import alasan_libur
from .views import alamat_absensi
from .views_admin import NAMA_BULAN, hitung_huruf


def data_kehadiran_guru(kelas):
    """Semua data kehadiran untuk dashboard guru. Kalau bukan wali kelas -> {} (kartu lama yang tampil)."""
    if kelas is None:
        return {}

    hari_ini = timezone.localdate()
    selesai = SesiAbsensi.objects.filter(kelas=kelas, status=SesiAbsensi.Status.SELESAI)

    # ---------- 1) Status absen HARI INI ----------
    sesi = SesiAbsensi.objects.filter(kelas=kelas, tanggal=hari_ini).first()
    libur = alasan_libur(hari_ini)
    if libur:
        status = 'libur'
    elif sesi is None:
        status = 'belum'
    else:
        status = sesi.status            # 'draft' / 'selesai'

    # Tombol kartu langsung ke daftar siswa (langkah 2), hemat satu klik
    url_isi = alamat_absensi(kelas, hari_ini, 2) if status != 'libur' else reverse('rekap_absensi')
    hari_ini_angka = hitung_huruf(sesi.kehadiran.all()) if sesi else None

    # ---------- 2) % bulan ini + selisih dengan bulan lalu ----------
    awal_bulan = hari_ini.replace(day=1)
    persen_bulan_ini = persen_dari_sesi(selesai.filter(tanggal__range=(awal_bulan, hari_ini)))
    tahun_lalu, bulan_lalu = mundur_bulan(hari_ini.year, hari_ini.month, 1)
    persen_bulan_lalu = persen_dari_sesi(selesai.filter(tanggal__year=tahun_lalu, tanggal__month=bulan_lalu))

    persen_tampil, label_persen, selisih = persen_bulan_ini, 'bulan ini', None
    if persen_bulan_ini is None and persen_bulan_lalu is not None:
        # Awal bulan belum ada data -> tampilkan bulan lalu, supaya kartu tidak kosong
        persen_tampil, label_persen = persen_bulan_lalu, f'{NAMA_BULAN[bulan_lalu]} (bulan lalu)'
    elif persen_bulan_ini is not None and persen_bulan_lalu is not None:
        selisih = round(persen_bulan_ini - persen_bulan_lalu, 1)

    # ---------- 3) Tren 6 bulan terakhir ----------
    tren_label, tren_nilai = [], []
    for n in range(5, -1, -1):
        tahun, bulan = mundur_bulan(hari_ini.year, hari_ini.month, n)
        tren_label.append(BULAN_PENDEK[bulan])
        tren_nilai.append(persen_dari_sesi(selesai.filter(tanggal__year=tahun, tanggal__month=bulan)))
    tahun_awal, bulan_awal = mundur_bulan(hari_ini.year, hari_ini.month, 5)

    return {
        'kh_status': status,
        'kh_libur': libur,
        'kh_url_isi': url_isi,
        'kh_hari_ini': hari_ini_angka,
        'kh_diubah': timezone.localtime(sesi.diubah_pada) if sesi else None,
        'kh_persen': persen_tampil,
        'kh_label_persen': label_persen,
        'kh_selisih': selisih,
        'kh_url_excel': f'{reverse("rekap_absensi")}?kelas={kelas.pk}&unduh=excel',
        'kh_ada_tren': any(v is not None for v in tren_nilai),
        'kh_label_tren': f'{NAMA_BULAN[bulan_awal]} {tahun_awal} – {NAMA_BULAN[hari_ini.month]} {hari_ini.year}',
        'kh_data_tren': {'label': tren_label, 'nilai': tren_nilai},
    }