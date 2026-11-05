from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Peran(models.TextChoices):
        ADMIN = 'admin', 'Administrator'
        GURU = 'guru', 'Guru'

    peran = models.CharField(max_length=10, choices=Peran.choices, default=Peran.GURU)
    nama_lengkap = models.CharField(max_length=100)
    nip = models.CharField('NIP', max_length=30, blank=True)
    foto = models.ImageField('Foto profil', upload_to='foto_profil/', blank=True)   # foto profil (boleh kosong)
    # 🆕 BARU: True = password masih password awal (NIP/username) dan harus diganti oleh pemilik akun
    wajib_ganti_password = models.BooleanField(default=False)

    REQUIRED_FIELDS = ['nama_lengkap']

    def save(self, *args, **kwargs):
        # superuser otomatis berperan admin
        if self.is_superuser:
            self.peran = self.Peran.ADMIN
        super().save(*args, **kwargs)

    def __str__(self):
        return self.nama_lengkap or self.username

    def password_awal(self):
        """🆕 BARU — Password awal akun: NIP. Kalau NIP kosong (mis. guru honorer), pakai username."""
        return self.nip.strip() or self.username

    @property
    def inisial(self):
        """Dua huruf awal nama untuk avatar bulat. Contoh: 'Siti Aminah' -> 'SA'."""
        kata = (self.nama_lengkap or self.username).split()
        return ''.join(k[0] for k in kata[:2]).upper()