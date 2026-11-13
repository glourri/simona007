# =====================================================================
# 🆕 urls_pengaturan.py — ALAMAT HALAMAN PENGATURAN (admin)
# =====================================================================
from django.urls import path

from . import views_pengaturan as v                       # "as v" = nama pendek, supaya baris di bawah tidak panjang

urlpatterns = [
    # Halaman utama Pengaturan
    path('pengaturan/', v.pengaturan, name='pengaturan'),
    # Tombol Simpan di kartu Profil Sekolah
    path('pengaturan/profil-sekolah/', v.profil_sekolah_simpan, name='profil_sekolah_simpan'),
    # Tombol Simpan di pop-up tambah/ubah periode
    path('pengaturan/periode/simpan/', v.periode_simpan, name='periode_simpan'),
    # <int:pk> = nomor id periode, mis. /pengaturan/periode/3/aktifkan/
    path('pengaturan/periode/<int:pk>/aktifkan/', v.periode_aktifkan, name='periode_aktifkan'),
    path('pengaturan/periode/<int:pk>/hapus/', v.periode_hapus, name='periode_hapus'),
    path('pengaturan/periode/<int:pk>/salin-jadwal/', v.salin_jadwal, name='salin_jadwal'),
    # 🆕 BARU (Kajol): hari libur
    path('pengaturan/libur/simpan/', v.libur_simpan, name='libur_simpan'),
    path('pengaturan/libur/<int:pk>/hapus/', v.libur_hapus, name='libur_hapus'),
]