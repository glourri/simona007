from django.contrib import admin

from .models import Jadwal, Kelas, MataPelajaran, Periode, Siswa


@admin.register(Kelas)
class KelasAdmin(admin.ModelAdmin):
    list_display = ['nama', 'wali_kelas']
    search_fields = ['nama']


@admin.register(MataPelajaran)
class MataPelajaranAdmin(admin.ModelAdmin):
    search_fields = ['nama']


@admin.register(Periode)
class PeriodeAdmin(admin.ModelAdmin):
    list_display = ['tahun_ajaran', 'semester', 'aktif']


@admin.register(Siswa)
class SiswaAdmin(admin.ModelAdmin):
    list_display = ['nis', 'nama_lengkap', 'jenis_kelamin', 'kelas', 'aktif']
    list_filter = ['kelas', 'jenis_kelamin', 'aktif']
    search_fields = ['nis', 'nama_lengkap']


@admin.register(Jadwal)
class JadwalAdmin(admin.ModelAdmin):
    list_display = ['hari', 'jam_mulai', 'jam_selesai', 'mata_pelajaran', 'kelas', 'guru', 'periode']
    list_filter = ['periode', 'hari', 'kelas']