from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone

from master.models import Jadwal, Periode
from nilai.models import Penilaian
from nilai.views import ambil_tugas_guru, susun_rekap
from absensi.ringkasan_guru import data_kehadiran_guru   # 🆕 BARU (Kajol): data kehadiran untuk dashboard guru

from .forms import DataDiriForm, FotoForm


class MasukView(LoginView):
    template_name = 'akun/login.html'
    redirect_authenticated_user = True

    def get_success_url(self):
        # ✏️ DIUBAH: kalau password masih password awal, langsung diarahkan ke Profil untuk menggantinya
        if self.request.user.wajib_ganti_password:
            messages.info(self.request, 'Demi keamanan, silakan ganti password awal Anda terlebih dahulu.')
            return reverse('profil')
        if self.request.user.peran == 'admin':
            return reverse('dashboard_admin')
        return reverse('dashboard_guru')


@login_required
def dashboard_admin(request):
    if request.user.peran != 'admin':
        return redirect('dashboard_guru')
    return render(request, 'akun/dashboard_sementara.html', {'judul': 'Dashboard Admin'})


# =====================================================================
# DASHBOARD GURU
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
    # 🆕 BARU (Kajol): kartu Isi Absensi, Kehadiran kelas Anda, dan grafik Tren Kehadiran
    konteks.update(data_kehadiran_guru(kelas_wali))
    return render(request, 'akun/dashboard_guru.html', konteks)


# =====================================================================
# HALAMAN "SEGERA HADIR" untuk menu yang belum dibuat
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


# =====================================================================
# HALAMAN PROFIL SAYA
# =====================================================================

NAMA_HARI = {1: 'Senin', 2: 'Selasa', 3: 'Rabu', 4: 'Kamis', 5: 'Jumat', 6: 'Sabtu'}


@login_required
def profil(request):
    pengguna = request.user
    aksi = request.POST.get('aksi', '')

    form_data = DataDiriForm(instance=pengguna)
    form_foto = FotoForm(instance=pengguna)
    form_password = PasswordChangeForm(pengguna)

    if request.method == 'POST':
        if aksi == 'data':
            form_data = DataDiriForm(request.POST, instance=pengguna)
            if form_data.is_valid():
                form_data.save()
                messages.success(request, 'Data diri berhasil diperbarui.')
                return redirect('profil')

        elif aksi == 'foto':
            foto_lama = pengguna.foto.name if pengguna.foto else ''
            form_foto = FotoForm(request.POST, request.FILES, instance=pengguna)   # FILES = file yang di-upload
            if form_foto.is_valid():
                form_foto.save()
                if foto_lama and foto_lama != pengguna.foto.name:
                    pengguna.foto.storage.delete(foto_lama)        # hapus file foto lama supaya tidak menumpuk
                messages.success(request, 'Foto profil berhasil diganti.')
                return redirect('profil')

        elif aksi == 'hapus_foto':
            if pengguna.foto:
                pengguna.foto.delete(save=True)                    # hapus file + kosongkan kolom foto
                messages.success(request, 'Foto profil dihapus.')
            return redirect('profil')

        elif aksi == 'password':
            form_password = PasswordChangeForm(pengguna, request.POST)
            if form_password.is_valid():
                pengguna = form_password.save()
                pengguna.wajib_ganti_password = False                  # ✏️ DIUBAH: tanda "wajib ganti" dimatikan
                pengguna.save(update_fields=['wajib_ganti_password'])
                update_session_auth_hash(request, pengguna)            # supaya tidak otomatis logout
                messages.success(request, 'Password berhasil diganti.')
                return redirect('profil')

        messages.error(request, 'Ada isian yang belum benar. Periksa kembali.')

    # Jadwal mengajar mingguan (guru saja), dikelompokkan per hari
    periode = Periode.objects.filter(aktif=True).first()
    jadwal_per_hari = []
    if periode and pengguna.peran == 'guru':
        semua_jadwal = (
            Jadwal.objects.filter(guru=pengguna, periode=periode)
            .select_related('kelas', 'mata_pelajaran')
            .order_by('hari', 'jam_mulai')
        )
        for nomor, nama in NAMA_HARI.items():
            jadwal_per_hari.append({
                'nama': nama,
                'daftar': [j for j in semua_jadwal if j.hari == nomor],
            })

    konteks = {
        'periode': periode,
        'form_data': form_data,
        'form_foto': form_foto,
        'form_password': form_password,
        'jadwal_per_hari': jadwal_per_hari,
        'mapel_diajar': ambil_tugas_guru(pengguna, periode) if periode and pengguna.peran == 'guru' else [],
        'kerangka': 'base_polos.html' if pengguna.peran == 'admin' else 'base_guru.html',
    }
    return render(request, 'akun/profil.html', konteks)