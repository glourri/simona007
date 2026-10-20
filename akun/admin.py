from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User


@admin.register(User)
class PenggunaAdmin(UserAdmin):
    list_display = ['username', 'nama_lengkap', 'peran', 'nip', 'is_active']
    list_filter = ['peran', 'is_active']
    fieldsets = UserAdmin.fieldsets + (
        ('Data Sekolah', {'fields': ('peran', 'nama_lengkap', 'nip')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('Data Sekolah', {'fields': ('peran', 'nama_lengkap', 'nip')}),
    )