from django import forms

from .models import Siswa


# =====================================================================
# 🆕 BARU — FORM DATA MASTER
# ModelForm = form yang dibuat otomatis dari kolom tabel.
# Validasi (wajib diisi, NIS tidak boleh dobel) ikut dari model.
# =====================================================================

class SiswaForm(forms.ModelForm):
    """Form tambah/ubah satu siswa (dipakai di pop-up)."""
    # Ditulis ulang supaya pilihannya pasti L/P dengan label yang jelas
    jenis_kelamin = forms.ChoiceField(
        label='Jenis kelamin',
        choices=[('L', 'Laki-laki'), ('P', 'Perempuan')],
    )

    class Meta:
        model = Siswa
        fields = ['nis', 'nama_lengkap', 'jenis_kelamin', 'kelas', 'aktif']
        labels = {
            'nis': 'NIS',
            'nama_lengkap': 'Nama lengkap',
            'kelas': 'Kelas',
            'aktif': 'Siswa aktif',
        }
