from django.contrib import admin

from .models import Nilai, Penilaian


class NilaiInline(admin.TabularInline):
    model = Nilai
    extra = 0


@admin.register(Penilaian)
class PenilaianAdmin(admin.ModelAdmin):
    list_display = ['__str__', 'periode', 'tanggal', 'dibuat_oleh']
    list_filter = ['periode', 'kelas', 'mata_pelajaran', 'jenis']
    inlines = [NilaiInline]