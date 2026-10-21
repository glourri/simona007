from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from master.models import Kelas, MataPelajaran, Periode, Siswa


class Penilaian(models.Model):
    class Jenis(models.TextChoices):
        ST = 'ST', 'Sumatif Tes (ST)'
        ASTS = 'ASTS', 'ASTS/PTS'
        ASAS = 'ASAS', 'ASAS/AAS'
        HARIAN = 'HARIAN', 'Nilai Harian'

    periode = models.ForeignKey(Periode, on_delete=models.PROTECT, related_name='penilaian')
    kelas = models.ForeignKey(Kelas, on_delete=models.PROTECT, related_name='penilaian')
    mata_pelajaran = models.ForeignKey(MataPelajaran, on_delete=models.PROTECT, related_name='penilaian')
    jenis = models.CharField(max_length=10, choices=Jenis.choices)
    bab = models.PositiveSmallIntegerField(null=True, blank=True)
    catatan = models.CharField(max_length=200, blank=True)
    tanggal = models.DateField(default=timezone.localdate)
    dibuat_oleh = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='penilaian')
    dibuat_pada = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Penilaian'
        ordering = ['jenis', 'bab', 'tanggal']

    def __str__(self):
        judul = self.get_jenis_display()
        if self.bab:
            judul += f' Bab {self.bab}'
        return f'{judul} - {self.mata_pelajaran} ({self.kelas})'


class Nilai(models.Model):
    penilaian = models.ForeignKey(Penilaian, on_delete=models.CASCADE, related_name='daftar_nilai')
    siswa = models.ForeignKey(Siswa, on_delete=models.PROTECT, related_name='nilai')
    angka = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(Decimal('100'))],
    )
    diperbarui_pada = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = 'Nilai'
        constraints = [
            models.UniqueConstraint(fields=['penilaian', 'siswa'], name='satu_nilai_per_siswa'),
        ]

    def __str__(self):
        return f'{self.siswa.nama_lengkap}: {self.angka}'