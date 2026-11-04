from django.urls import path

from . import views

urlpatterns = [
    path('absensi/isi/', views.isi_absensi, name='isi_absensi'),                       # LAMA
    path('absensi/simpan-draft/', views.simpan_draft, name='simpan_draft'),            # BARU: alamat "kotak surat" draft
]