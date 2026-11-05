from django import forms

from .models import User


# =====================================================================
# FORM UNTUK HALAMAN PROFIL SAYA
# =====================================================================

class DataDiriForm(forms.ModelForm):
    """Form edit nama lengkap & NIP. ModelForm = form yang dibuat otomatis dari kolom tabel."""
    class Meta:
        model = User
        fields = ['nama_lengkap', 'nip']
        labels = {'nama_lengkap': 'Nama lengkap', 'nip': 'NIP'}


class FotoForm(forms.ModelForm):
    """Form upload foto profil."""
    BATAS_UKURAN = 2 * 1024 * 1024        # 2 MB, dalam satuan byte

    class Meta:
        model = User
        fields = ['foto']

    def clean_foto(self):
        # clean_<nama kolom> = pemeriksaan tambahan untuk kolom itu, dijalankan otomatis oleh Django
        foto = self.cleaned_data.get('foto')
        if not foto:
            raise forms.ValidationError('Pilih file foto terlebih dahulu.')
        if foto.size > self.BATAS_UKURAN:
            raise forms.ValidationError('Ukuran foto maksimal 2 MB.')
        return foto


# =====================================================================
# 🆕 BARU — FORM KELOLA PENGGUNA (dipakai admin di pop-up)
# =====================================================================

class PenggunaForm(forms.ModelForm):
    """Form tambah/ubah akun. Password TIDAK diisi di sini: otomatis = NIP (atau username)."""
    class Meta:
        model = User
        fields = ['username', 'nama_lengkap', 'nip', 'peran']
        labels = {'username': 'Username', 'nama_lengkap': 'Nama lengkap', 'nip': 'NIP', 'peran': 'Peran'}
        help_texts = {'username': ''}          # sembunyikan teks bantuan bawaan Django yang panjang