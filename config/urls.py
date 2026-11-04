from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('akun.urls')),
    path('', include('nilai.urls')),
    path('', include('master.urls')), # BARU: halaman Data Master
    path('', include('absensi.urls')),   # <-- BARU (Kajol): alamat-alamat milik app absensi
]

# BARU: saat masih tahap pengembangan (DEBUG=True), Django ikut melayani file di folder media
# supaya foto profil bisa tampil di browser
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)