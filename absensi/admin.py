from django.contrib import admin

from .models import HariLibur, KehadiranSiswa, SesiAbsensi


# BARU: Hari Libur bisa diisi admin lewat /admin/
@admin.register(HariLibur)
class HariLiburAdmin(admin.ModelAdmin):
    list_display = ('keterangan', 'tanggal_mulai', 'tanggal_selesai')


# BARU: tabel kehadiran tampil di dalam halaman sesi (biar gampang dicek developer)
class KehadiranSiswaInline(admin.TabularInline):
    model = KehadiranSiswa
    extra = 0


# BARU: daftar sesi absensi, bisa difilter per kelas/status
@admin.register(SesiAbsensi)
class SesiAbsensiAdmin(admin.ModelAdmin):
    list_display = ('kelas', 'tanggal', 'status', 'diisi_oleh', 'diubah_pada')
    list_filter = ('kelas', 'status', 'periode')
    inlines = [KehadiranSiswaInline]