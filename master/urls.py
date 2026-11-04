from django.urls import path

from . import views

# Alamat halaman Data Master
urlpatterns = [
    path('data-master/', views.data_master, name='data_master'),
    path('data-master/siswa/simpan/', views.siswa_simpan, name='siswa_simpan'),
    path('data-master/siswa/<int:pk>/hapus/', views.siswa_hapus, name='siswa_hapus'),
    # 🆕 BARU — kelas
    path('data-master/kelas/simpan/', views.kelas_simpan, name='kelas_simpan'),
    path('data-master/kelas/<int:pk>/hapus/', views.kelas_hapus, name='kelas_hapus'),
    path('data-master/kelas/<int:pk>/', views.kelas_detail, name='kelas_detail'),
    # 🆕 BARU — mata pelajaran & jadwal
    path('data-master/mapel/simpan/', views.mapel_simpan, name='mapel_simpan'),
    path('data-master/mapel/<int:pk>/hapus/', views.mapel_hapus, name='mapel_hapus'),
    path('data-master/jadwal/simpan/', views.jadwal_simpan, name='jadwal_simpan'),
    path('data-master/jadwal/<int:pk>/hapus/', views.jadwal_hapus, name='jadwal_hapus'),
]
