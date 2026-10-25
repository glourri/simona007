from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone                          # ➕ BARU: untuk jam & tanggal sekarang

from master.models import Jadwal, Periode                  # ➕ BARU
from nilai.models import Penilaian                         # ➕ BARU
from nilai.views import ambil_tugas_guru, susun_rekap      # ➕ BARU: pinjam fungsi dari app nilai


class MasukView(LoginView):
    template_name = 'akun/login.html'
    redirect_authenticated_user = True

    def get_success_url(self):
        if self.request.user.peran == 'admin':
            return reverse('dashboard_admin')
        return reverse('dashboard_guru')


@login_required
def dashboard_admin(request):
    if request.user.peran != 'admin':
        return redirect('dashboard_guru')
    return render(request, 'akun/dashboard_sementara.html', {'judul': 'Dashboard Admin'})


# =====================================================================
# ✏️ DIUBAH — DASHBOARD GURU (dulu cuma tulisan "Selamat datang")
# =====================================================================

@login_required
def dashboard_guru(request):
    if request.user.peran != 'guru':
        return redirect('dashboard_admin')

    sekarang = timezone.localtime()                      # jam & tanggal sekarang (zona Asia/Makassar)
    periode = Periode.objects.filter(aktif=True).first()

    # 1. Sapaan sesuai jam
    if sekarang.hour < 11:
        sapaan = 'Selamat pagi'
    elif sekarang.hour < 15:
        sapaan = 'Selamat siang'
    elif sekarang.hour < 18:
        sapaan = 'Selamat sore'
    else:
        sapaan = 'Selamat malam'

    # 2. Kelas perwalian (kalau guru ini wali kelas)
    kelas_wali = request.user.kelas_perwalian.first()
    jumlah_siswa_wali = kelas_wali.siswa.filter(aktif=True).count() if kelas_wali else 0

    # 3. Jadwal mengajar hari ini. weekday(): Senin=0 ... Minggu=6, sedangkan tabel Jadwal: Senin=1
    jadwal_hari_ini = []
    if periode:
        jadwal_hari_ini = (
            Jadwal.objects.filter(guru=request.user, periode=periode, hari=sekarang.weekday() + 1)
            .select_related('kelas', 'mata_pelajaran')
            .order_by('jam_mulai')
        )

    # 4. Progres nilai per kelas + mapel yang diajar
    progres_nilai = []
    if periode:
        for kelas, mapel in ambil_tugas_guru(request.user, periode):
            rekap = susun_rekap(kelas, mapel, periode)          # mesin rekap yang sama dengan halaman Rekap
            kolom = Penilaian.objects.filter(periode=periode, kelas=kelas, mata_pelajaran=mapel)
            jumlah = rekap['jumlah_siswa']
            progres_nilai.append({
                'kelas': kelas,
                'mapel': mapel,
                'jumlah_st': len(rekap['kolom_st']),
                'ada_asts': kolom.filter(jenis=Penilaian.Jenis.ASTS).exists(),
                'ada_asas': kolom.filter(jenis=Penilaian.Jenis.ASAS).exists(),
                'jumlah_siswa': jumlah,
                'jumlah_lengkap': rekap['jumlah_lengkap'],
                'persen': round(rekap['jumlah_lengkap'] * 100 / jumlah) if jumlah else 0,
            })

    konteks = {
        'periode': periode,
        'sekarang': sekarang,
        'sapaan': sapaan,
        'kelas_wali': kelas_wali,
        'jumlah_siswa_wali': jumlah_siswa_wali,
        'jadwal_hari_ini': jadwal_hari_ini,
        'progres_nilai': progres_nilai,
    }
    return render(request, 'akun/dashboard_guru.html', konteks)


# =====================================================================
# 🆕 BARU — HALAMAN "SEGERA HADIR" untuk menu yang belum dibuat (absensi, profil)
# =====================================================================

@login_required
def segera_hadir(request, fitur):
    nama_fitur = {
        'isi-absensi': 'Isi Absensi',
        'rekap-absensi': 'Riwayat & Rekap Absensi',
        'profil': 'Profil Saya',
    }.get(fitur, 'Fitur ini')                                   # nama yang tampil di judul halaman
    konteks = {
        'periode': Periode.objects.filter(aktif=True).first(),
        'nama_fitur': nama_fitur,
        'fitur': fitur,
    }
    return render(request, 'akun/segera_hadir.html', konteks)