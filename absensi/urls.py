from django.urls import path

from . import laporan, views, views_admin

urlpatterns = [
    # ----- Sisi GURU (sudah ada) -----
    path('absensi/isi/', views.isi_absensi, name='isi_absensi'),
    path('absensi/simpan-draft/', views.simpan_draft, name='simpan_draft'),
    path('absensi/simpan-permanen/', views.simpan_permanen, name='simpan_permanen'),
    path('absensi/rekap/', views.rekap_absensi, name='rekap_absensi'),

    # ----- 🆕 BARU: Sisi ADMIN -----
    path('absensi/monitoring/', views_admin.monitoring_kehadiran, name='monitoring_kehadiran'),
    path('absensi/rekap-kehadiran/', views_admin.rekap_kehadiran, name='rekap_kehadiran'),
    path('absensi/detail/<int:pk>/', views_admin.detail_absensi, name='detail_absensi'),

    # ----- 🆕 BARU (Tahap 3): Laporan, dipakai guru & admin -----
    path('laporan/', laporan.laporan, name='laporan'),
]