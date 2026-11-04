from django.urls import path

from . import views

urlpatterns = [
    path('absensi/isi/', views.isi_absensi, name='isi_absensi'),                          # LAMA
    path('absensi/simpan-draft/', views.simpan_draft, name='simpan_draft'),               # LAMA
    path('absensi/simpan-permanen/', views.simpan_permanen, name='simpan_permanen'),      # LAMA
    path('absensi/rekap/', views.rekap_absensi, name='rekap_absensi'),                    # BARU
]