from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('akun.urls')),
    path('', include('nilai.urls')),
    path('', include('master.urls')),            # (Lulu) halaman Data Master
    path('', include('master.urls_pengaturan')), # 🆕 (Lulu) halaman Pengaturan
    path('', include('akun.urls_pengguna')),     # (Lulu) halaman Kelola Pengguna
    path('', include('absensi.urls')),           # (Kajol) alamat-alamat milik app absensi
]

# Saat masih tahap pengembangan (DEBUG=True), Django ikut melayani file di folder media
# supaya foto profil bisa tampil di browser
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)