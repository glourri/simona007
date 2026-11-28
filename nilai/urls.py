from django.urls import path
from . import views

urlpatterns = [
    path('guru/input-nilai/', views.input_nilai, name='input_nilai'),
    path('guru/input-nilai/tambah-kolom/', views.tambah_kolom, name='tambah_kolom'),
    path('guru/input-nilai/hapus-kolom/<int:pk>/', views.hapus_kolom, name='hapus_kolom'),
    path('guru/rekap-nilai/', views.rekap_nilai, name='rekap_nilai'),
    path('guru/rekap-nilai/export/', views.export_nilai_guru, name='export_nilai_guru'),   # 🆕 unduh Excel nilai (guru)
    path('rapor/', views.nilai_rapor, name='nilai_rapor'),
    path('monitoring-nilai/', views.monitoring_nilai, name='monitoring_nilai'),
    path('rekap-nilai-sekolah/', views.rekap_sekolah, name='rekap_sekolah'),
    path('rekap-nilai-sekolah/export/', views.export_rekap_sekolah, name='export_rekap_sekolah'),   # ➕ export Excel
]