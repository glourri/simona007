# =====================================================================
# ✏️ DIUBAH (Kajol, Revisi Tahap 4) - Dashboard Admin
#
# Dashboard = hal yang perlu DIURUS admin, bukan grafik.
#   - 4 kartu angka            : total siswa, total guru, kehadiran hari ini, nilai (punya Lulu)
#     ✏️ DIUBAH (Lulu): kartu ke-4 "Rata-rata Nilai Sekolah" diganti "Kelengkapan Nilai"
#   - Status Input Guru        : wali kelas mana yang sudah / belum absen hari ini
#   - 🆕 Kelas yang perlu diperhatikan : kehadiran terendah BULAN INI (dipindah dari Monitoring)
#   - 🆕 10 Siswa yang perlu diperhatikan : BULAN INI, semua kelas (dipindah dari Monitoring)
#
# ❌ DIHAPUS: grafik tren & grafik per kelas (pindah ke Monitoring), kotak "Perlu Perhatian"
#            (dobel dengan 10 siswa), unduhan ?unduh=excel (sudah ada di menu Laporan).
#
# Rumus & fungsi hitung DIPAKAI ULANG dari absensi/views_admin.py.
# =====================================================================
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q                # 🆕 (Lulu) untuk menghitung nilai yang sudah terisi
from django.shortcuts import redirect, render
from django.utils import timezone

from absensi.models import SesiAbsensi
# ✏️ DIUBAH: BULAN_PENDEK, mundur_bulan, persen_dari_sesi sekarang tinggal di views_admin.py.
# Tetap di-import di sini karena absensi/ringkasan_guru.py mengambilnya dari file ini.
from absensi.views_admin import (
    BULAN_PENDEK, NAMA_BULAN, mundur_bulan, persen_dari_sesi, persen_per_kelas, rekap_per_siswa, top_jarang_masuk,
)
from master.models import Kelas, Periode, Siswa      # ✏️ (Lulu) tambah Periode
from nilai.models import Penilaian                   # 🆕 (Lulu) data kolom penilaian


# =====================================================================
# 🆕 (Lulu) KARTU "KELENGKAPAN NILAI"
# Berapa persen nilai WAJIB (ST, ASTS, ASAS) yang sudah diinput guru di periode aktif.
# Cara hitungnya sama dengan halaman Monitoring Nilai, jadi angkanya pasti cocok:
#   - setiap kolom penilaian punya "kursi" sebanyak siswa aktif di kelasnya
#   - terisi = kursi yang sudah ada nilainya
#   - persen = semua kursi terisi / semua kursi
# Nilai harian tidak dihitung (sifatnya opsional).
# =====================================================================
def hitung_kelengkapan_nilai():
    periode = Periode.objects.filter(aktif=True).first()
    if periode is None:
        return None

    # Jumlah siswa aktif per kelas, contoh: {id_kelas_1A: 10, id_kelas_1B: 10}
    siswa_per_kelas = dict(
        Siswa.objects.filter(aktif=True).values('kelas').annotate(jumlah=Count('id')).values_list('kelas', 'jumlah')
    )
    # Semua kolom penilaian wajib di periode aktif + jumlah siswa aktif yang sudah punya nilai
    daftar_penilaian = (
        Penilaian.objects.filter(periode=periode)
        .exclude(jenis=Penilaian.Jenis.HARIAN)
        .annotate(terisi=Count('daftar_nilai', filter=Q(daftar_nilai__siswa__aktif=True)))
    )

    semua_kursi = kursi_terisi = jumlah_kolom = belum_lengkap = 0
    for penilaian in daftar_penilaian:
        jumlah_siswa = siswa_per_kelas.get(penilaian.kelas_id, 0)
        if jumlah_siswa == 0:
            continue                                     # kelas tanpa siswa aktif tidak dihitung
        jumlah_kolom += 1
        semua_kursi += jumlah_siswa
        kursi_terisi += min(penilaian.terisi, jumlah_siswa)
        if penilaian.terisi < jumlah_siswa:
            belum_lengkap += 1                           # kolom ini masih ada siswa yang belum dinilai

    if semua_kursi == 0:
        return None                                      # belum ada nilai sama sekali di periode ini
    return {
        'persen': round(kursi_terisi * 100 / semua_kursi, 1),
        'jumlah_kolom': jumlah_kolom,
        'belum_lengkap': belum_lengkap,
    }


@login_required
def dashboard_admin(request):
    if request.user.peran != 'admin':
        return redirect('dashboard_guru')

    hari_ini = timezone.localdate()
    jam = timezone.localtime().hour
    salam = 'Selamat pagi' if jam < 11 else 'Selamat siang' if jam < 15 else 'Selamat sore' if jam < 18 else 'Selamat malam'

    semua_kelas = list(Kelas.objects.select_related('wali_kelas').order_by('nama'))
    selesai = SesiAbsensi.objects.filter(status=SesiAbsensi.Status.SELESAI)

    # ---------- Kartu "Kehadiran Hari Ini" + selisih dengan hari sekolah sebelumnya ----------
    persen_hari_ini = persen_dari_sesi(selesai.filter(tanggal=hari_ini))
    selisih_kemarin, label_pembanding = None, ''
    tanggal_lalu = (selesai.filter(tanggal__lt=hari_ini).order_by('-tanggal')
                    .values_list('tanggal', flat=True).first())
    if persen_hari_ini is not None and tanggal_lalu:
        persen_lalu = persen_dari_sesi(selesai.filter(tanggal=tanggal_lalu))
        if persen_lalu is not None:
            selisih_kemarin = round(persen_hari_ini - persen_lalu, 1)
            selisih_hari = (hari_ini - tanggal_lalu).days
            label_pembanding = 'dari kemarin' if selisih_hari == 1 else f'dari {tanggal_lalu.day} {BULAN_PENDEK[tanggal_lalu.month]}'

    # ---------- Status Input Guru: status absen tiap kelas hari ini ----------
    status_hari_ini = dict(SesiAbsensi.objects.filter(tanggal=hari_ini).values_list('kelas_id', 'status'))
    status_guru = []
    # ✏️ DIUBAH (Kajol): kelas yang tidak punya siswa aktif (mis. kelas lama "3", "4") tidak ikut ditampilkan,
    # karena kelas kosong memang tidak perlu diabsen
    ada_siswa = set(Siswa.objects.filter(aktif=True).values_list('kelas_id', flat=True))
    for k in semua_kelas:
        if k.id not in ada_siswa:
            continue
        status_guru.append({
            'kelas': k,
            'guru': k.wali_kelas,
            'status': status_hari_ini.get(k.id, 'belum'),  # 'selesai' / 'draft' / 'belum'
        })
    jumlah_kelas_selesai = sum(1 for s in status_guru if s['status'] == 'selesai')

    # ---------- 🆕 BULAN INI: kelas terendah + 10 siswa yang perlu diperhatikan ----------
    selesai_bulan_ini = selesai.filter(tanggal__range=(hari_ini.replace(day=1), hari_ini))
    label_bulan = f'Bulan ini ({NAMA_BULAN[hari_ini.month]} {hari_ini.year})'

    per_kelas = [p for p in persen_per_kelas(selesai_bulan_ini, semua_kelas) if p['persen'] is not None]
    terendah = min(per_kelas, key=lambda p: p['persen']) if per_kelas else None

    top10 = top_jarang_masuk(rekap_per_siswa(selesai_bulan_ini, semua_kelas))

    return render(request, 'beranda/dashboard_admin.html', {
        'menu_aktif': 'dashboard',
        'salam': salam,
        'hari_ini': hari_ini,
        'total_siswa': Siswa.objects.filter(aktif=True).count(),
        'total_kelas': len(ada_siswa),           # ✏️ DIUBAH (Kajol): hanya kelas yang punya siswa aktif
        'total_guru': get_user_model().objects.filter(peran='guru', is_active=True).count(),
        'persen_hari_ini': persen_hari_ini,
        'selisih_kemarin': selisih_kemarin,
        'label_pembanding': label_pembanding,
        'status_guru': status_guru,
        'jumlah_kelas_selesai': jumlah_kelas_selesai,
        'label_bulan': label_bulan,
        'terendah': terendah,
        'top10': top10,
        'kelengkapan_nilai': hitung_kelengkapan_nilai(),   # 🆕 (Lulu) kartu ke-4
    })