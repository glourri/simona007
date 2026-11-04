from django.urls import path

from . import views

# 🆕 BARU — alamat halaman Data Master
urlpatterns = [
    path('data-master/', views.data_master, name='data_master'),
    path('data-master/siswa/simpan/', views.siswa_simpan, name='siswa_simpan'),
    path('data-master/siswa/<int:pk>/hapus/', views.siswa_hapus, name='siswa_hapus'),
]
