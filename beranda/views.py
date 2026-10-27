# ===== IMPOR: "meminjam" alat dari Django dan app lain =====
from django.contrib.auth import get_user_model                 # alat untuk mengambil model User
from django.contrib.auth.decorators import login_required      # penjaga pintu: wajib login
from django.shortcuts import redirect, render                  # redirect = lempar ke halaman lain, render = tampilkan HTML
from django.utils import timezone                              # alat jam & tanggal (ikut zona di settings)

from master.models import Kelas, Siswa                         # pinjam tabel Kelas & Siswa dari app master (buatan Lulu)

User = get_user_model()                                        # ambil model User milik app akun (cara resmi Django)


# ===== FUNGSI BARU: memilih ucapan salam sesuai jam =====
def ucapan_salam():
    jam = timezone.localtime().hour    # jam sekarang (0-23), zona WITA
    if jam < 11:
        return 'Selamat pagi'
    if jam < 15:
        return 'Selamat siang'
    if jam < 18:
        return 'Selamat sore'
    return 'Selamat malam'


# ===== FUNGSI BARU: halaman beranda admin =====
@login_required                                  # kalau belum login -> dilempar ke halaman login
def dashboard_admin(request):
    # Guru yang iseng buka alamat admin dikembalikan ke dashboard guru
    if request.user.peran != 'admin':
        return redirect('dashboard_guru')

    # "Titipan" data untuk ditampilkan di HTML
    konteks = {
        'menu_aktif': 'dashboard',                                              # menu sidebar yang disorot hijau
        'salam': ucapan_salam(),                                                # "Selamat pagi/siang/sore/malam"
        'hari_ini': timezone.localdate(),                                       # tanggal hari ini
        'total_siswa': Siswa.objects.filter(aktif=True).count(),                # jumlah siswa aktif
        'total_kelas': Kelas.objects.count(),                                   # jumlah kelas
        'total_guru': User.objects.filter(peran='guru', is_active=True).count(),  # jumlah akun guru aktif
    }

    # Tampilkan file HTML beranda sambil membawa titipan data di atas
    return render(request, 'beranda/dashboard_admin.html', konteks)