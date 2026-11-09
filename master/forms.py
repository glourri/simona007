from django import forms

from .models import Jadwal, Kelas, MataPelajaran, Siswa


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


class KelasForm(forms.ModelForm):
    """🆕 BARU — Form tambah/ubah kelas (dipakai di pop-up tab Kelas)."""
    class Meta:
        model = Kelas
        fields = ['nama', 'wali_kelas']
        labels = {'nama': 'Nama kelas', 'wali_kelas': 'Wali kelas'}


class MapelForm(forms.ModelForm):
    """🆕 BARU — Form tambah/ubah mata pelajaran (pop-up tab Mata Pelajaran)."""
    class Meta:
        model = MataPelajaran
        fields = ['nama']
        labels = {'nama': 'Nama mata pelajaran'}


NAMA_HARI = [(1, 'Senin'), (2, 'Selasa'), (3, 'Rabu'), (4, 'Kamis'), (5, 'Jumat'), (6, 'Sabtu')]


class JadwalForm(forms.ModelForm):
    """🆕 BARU — Form tambah/ubah jadwal (pop-up tab Jadwal), lengkap dengan cek bentrok."""
    # TypedChoiceField = pilihan yang hasilnya langsung diubah jadi angka (coerce=int)
    hari = forms.TypedChoiceField(label='Hari', choices=NAMA_HARI, coerce=int)

    class Meta:
        model = Jadwal
        fields = ['hari', 'jam_mulai', 'jam_selesai', 'kelas', 'mata_pelajaran', 'guru']
        labels = {
            'jam_mulai': 'Jam mulai', 'jam_selesai': 'Jam selesai',
            'kelas': 'Kelas', 'mata_pelajaran': 'Mata pelajaran', 'guru': 'Guru',
        }

    def clean(self):
        # clean() = pemeriksaan tambahan yang melibatkan beberapa kolom sekaligus
        data = super().clean()
        mulai, selesai = data.get('jam_mulai'), data.get('jam_selesai')
        hari, kelas, guru = data.get('hari'), data.get('kelas'), data.get('guru')
        periode = self.instance.periode                  # diisi views sebelum form diperiksa

        if mulai and selesai and selesai <= mulai:
            raise forms.ValidationError('Jam selesai harus lebih lambat dari jam mulai.')

        if mulai and selesai and hari and periode:
            # Dua jadwal BENTROK kalau di hari yang sama, waktunya saling menimpa:
            # (mulai lain < selesai ini) DAN (selesai lain > mulai ini)
            sama_waktu = Jadwal.objects.filter(
                periode=periode, hari=hari, jam_mulai__lt=selesai, jam_selesai__gt=mulai,
            ).exclude(pk=self.instance.pk)               # jangan bandingkan dengan dirinya sendiri (saat ubah)

            bentrok_kelas = sama_waktu.filter(kelas=kelas).select_related('mata_pelajaran').first() if kelas else None
            if bentrok_kelas:
                raise forms.ValidationError(
                    f'Bentrok: kelas {kelas.nama} sudah ada {bentrok_kelas.mata_pelajaran.nama} '
                    f'pukul {bentrok_kelas.jam_mulai:%H.%M}–{bentrok_kelas.jam_selesai:%H.%M} di hari itu.')

            bentrok_guru = sama_waktu.filter(guru=guru).select_related('kelas').first() if guru else None
            if bentrok_guru:
                raise forms.ValidationError(
                    f'Bentrok: {guru.nama_lengkap or guru.username} sudah mengajar di kelas {bentrok_guru.kelas.nama} '
                    f'pukul {bentrok_guru.jam_mulai:%H.%M}–{bentrok_guru.jam_selesai:%H.%M} di hari itu.')
        return data




# =====================================================================
# 🆕 BARU — FORM HALAMAN PENGATURAN
# =====================================================================
import re                                                  # re = alat untuk mengecek pola teks, mis. "2025/2026"

from .models import Periode, ProfilSekolah                 # tabel yang dipakai form di bawah


class PeriodeForm(forms.ModelForm):
    """🆕 Form tambah/ubah periode (tahun ajaran + semester). Status aktif diatur lewat tombol terpisah."""

    class Meta:
        model = Periode
        fields = ['tahun_ajaran', 'semester']
        labels = {'tahun_ajaran': 'Tahun ajaran', 'semester': 'Semester'}
        widgets = {'tahun_ajaran': forms.TextInput(attrs={'placeholder': 'contoh: 2026/2027'})}

    def clean_tahun_ajaran(self):
        """🆕 Cek format tahun ajaran harus "2026/2027" dan tahun kedua = tahun pertama + 1."""
        teks = self.cleaned_data['tahun_ajaran'].strip()
        cocok = re.fullmatch(r'(\d{4})/(\d{4})', teks)       # pola: 4 angka / 4 angka
        if not cocok:
            raise forms.ValidationError('Format tahun ajaran harus seperti 2026/2027.')
        awal, akhir = int(cocok.group(1)), int(cocok.group(2))
        if akhir != awal + 1:
            raise forms.ValidationError('Tahun kedua harus tahun pertama + 1, misalnya 2026/2027.')
        return teks

    def clean(self):
        """🆕 Cegah periode dobel (tahun ajaran + semester yang sama)."""
        data = super().clean()
        tahun, semester = data.get('tahun_ajaran'), data.get('semester')
        if tahun and semester:
            sama = Periode.objects.filter(tahun_ajaran=tahun, semester=semester)
            if self.instance.pk:                           # sedang mengubah -> jangan bandingkan dengan dirinya sendiri
                sama = sama.exclude(pk=self.instance.pk)
            if sama.exists():
                raise forms.ValidationError(f'Periode {tahun} semester {semester} sudah ada.')
        return data


class ProfilSekolahForm(forms.ModelForm):
    """🆕 Form ubah profil sekolah (nama, NPSN, alamat, kepala sekolah)."""

    class Meta:
        model = ProfilSekolah
        fields = ['nama_sekolah', 'npsn', 'alamat', 'kepala_sekolah', 'nip_kepala_sekolah']
        labels = {'nama_sekolah': 'Nama sekolah'}