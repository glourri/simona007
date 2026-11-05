from django.urls import path

from . import views_pengguna as views

# 🆕 BARU — alamat halaman Kelola Pengguna
urlpatterns = [
    path('kelola-pengguna/', views.kelola_pengguna, name='kelola_pengguna'),
    path('kelola-pengguna/simpan/', views.pengguna_simpan, name='pengguna_simpan'),
    path('kelola-pengguna/<int:pk>/reset-password/', views.pengguna_reset_password, name='pengguna_reset_password'),
    path('kelola-pengguna/<int:pk>/status/', views.pengguna_ubah_status, name='pengguna_ubah_status'),
]