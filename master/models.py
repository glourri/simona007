from django.conf import settings
from django.db import models


class Kelas(models.Model):
    nama = models.CharField(max_length=10, unique=True)

    #wali kelas foreign key = "nyambung ke tabel lain", di sini tabel akun (user)
    wali_kelas = models.ForeignKey(
        settings.AUTH_USER_MODEL, #tabel tujuan: akun pengguna (app akun)
        on_delete=models.SET_NULL, #jika wali kelas dihapus, set null
        null=True, #data boleh null
        blank=True, #boleh kosong
        related_name='kelas_perwalian',
        limit_choices_to={'peran': 'guru'},
    )

    class Meta:
        verbose_name_plural = 'Kelas'
        ordering = ['nama']

    def __str__(self):
        return self.nama


class MataPelajaran(models.Model):
    nama = models.CharField(max_length=100, unique=True)

    class Meta:
        verbose_name = 'Mata Pelajaran'
        verbose_name_plural = 'Mata Pelajaran'
        ordering = ['nama']

    def __str__(self):
        return self.nama


class Periode(models.Model):
    class Semester(models.IntegerChoices):
        SATU = 1, 'Semester 1'
        DUA = 2, 'Semester 2'

    tahun_ajaran = models.CharField(max_length=9, help_text='Contoh: 2025/2026')
    semester = models.PositiveSmallIntegerField(choices=Semester.choices)
    aktif = models.BooleanField(default=False)

    class Meta:
        verbose_name_plural = 'Periode'
        ordering = ['-tahun_ajaran', '-semester']
        constraints = [
            models.UniqueConstraint(fields=['tahun_ajaran', 'semester'], name='periode_unik'),
        ]

    def save(self, *args, **kwargs):
        if self.aktif:
            Periode.objects.exclude(pk=self.pk).update(aktif=False)
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.tahun_ajaran} - {self.get_semester_display()}'


class Siswa(models.Model):
    class JenisKelamin(models.TextChoices):
        LAKI_LAKI = 'L', 'Laki-laki'
        PEREMPUAN = 'P', 'Perempuan'

    nis = models.CharField('NIS', max_length=20, unique=True)
    nama_lengkap = models.CharField(max_length=100)
    jenis_kelamin = models.CharField(max_length=1, choices=JenisKelamin.choices)
    kelas = models.ForeignKey(Kelas, on_delete=models.PROTECT, related_name='siswa')
    aktif = models.BooleanField(default=True)

    class Meta:
        verbose_name_plural = 'Siswa'
        ordering = ['kelas__nama', 'nama_lengkap']

    def __str__(self):
        return f'{self.nama_lengkap} ({self.nis})'


class Jadwal(models.Model):
    class Hari(models.IntegerChoices):
        SENIN = 1, 'Senin'
        SELASA = 2, 'Selasa'
        RABU = 3, 'Rabu'
        KAMIS = 4, 'Kamis'
        JUMAT = 5, 'Jumat'
        SABTU = 6, 'Sabtu'

    periode = models.ForeignKey(Periode, on_delete=models.PROTECT, related_name='jadwal')
    guru = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='jadwal',
        limit_choices_to={'peran': 'guru'},
    )
    kelas = models.ForeignKey(Kelas, on_delete=models.PROTECT, related_name='jadwal')
    mata_pelajaran = models.ForeignKey(MataPelajaran, on_delete=models.PROTECT, related_name='jadwal')
    hari = models.PositiveSmallIntegerField(choices=Hari.choices)
    jam_mulai = models.TimeField()
    jam_selesai = models.TimeField()

    class Meta:
        verbose_name_plural = 'Jadwal'
        ordering = ['hari', 'jam_mulai']

    def __str__(self):
        return f'{self.get_hari_display()} {self.jam_mulai:%H.%M} - {self.mata_pelajaran} ({self.kelas})'

    

# =====================================================================
# 🆕 BARU — PROFIL SEKOLAH (cuma 1 baris data, dipakai di halaman Pengaturan)
# Nanti bisa dipakai untuk kop Excel / rapor (nama sekolah, kepala sekolah)
# =====================================================================
class ProfilSekolah(models.Model):
    nama_sekolah = models.CharField(max_length=100, default='SDN 007 Loa Janan')
    npsn = models.CharField('NPSN', max_length=20, blank=True)          # blank=True -> boleh dikosongkan
    alamat = models.CharField(max_length=200, blank=True)
    kepala_sekolah = models.CharField('Nama kepala sekolah', max_length=100, blank=True)
    nip_kepala_sekolah = models.CharField('NIP kepala sekolah', max_length=30, blank=True)

    class Meta:
        verbose_name_plural = 'Profil sekolah'

    def __str__(self):
        return self.nama_sekolah

    @classmethod
    def ambil(cls):
        """🆕 Ambil profil sekolah. Selalu baris nomor 1; kalau belum ada, dibuat otomatis."""
        profil, _ = cls.objects.get_or_create(pk=1)
        return profil


