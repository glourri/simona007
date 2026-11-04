from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from master.models import Kelas, Periode, Siswa   # pinjam tabel buatan Lulu


# ===== TABEL BARU: HariLibur (diisi admin, mis. tanggal merah & libur semester) =====
class HariLibur(models.Model):
    tanggal_mulai = models.DateField()
    tanggal_selesai = models.DateField(help_text='Kalau libur cuma sehari, isi sama dengan tanggal mulai.')
    keterangan = models.CharField(max_length=100, help_text='Contoh: Libur Semester Ganjil')

    class Meta:
        verbose_name = 'Hari Libur'
        verbose_name_plural = 'Hari Libur'
        ordering = ['tanggal_mulai']

    # FUNGSI BARU: cek isian admin masuk akal (selesai tidak boleh sebelum mulai)
    def clean(self):
        if self.tanggal_mulai and self.tanggal_selesai and self.tanggal_selesai < self.tanggal_mulai:
            raise ValidationError('Tanggal selesai tidak boleh sebelum tanggal mulai.')

    # FUNGSI BARU: cari libur yang mencakup tanggal tertentu (kosong = bukan hari libur)
    @classmethod
    def cari(cls, tanggal):
        return cls.objects.filter(tanggal_mulai__lte=tanggal, tanggal_selesai__gte=tanggal).first()

    def __str__(self):
        return f'{self.keterangan} ({self.tanggal_mulai:%d/%m/%Y} - {self.tanggal_selesai:%d/%m/%Y})'


# ===== TABEL BARU: SesiAbsensi = satu "halaman" buku absen (1 kelas, 1 tanggal) =====
class SesiAbsensi(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'          # sudah mulai diisi, belum dikonfirmasi
        SELESAI = 'selesai', 'Selesai'    # sudah disimpan permanen (masih bisa diedit)

    kelas = models.ForeignKey(Kelas, on_delete=models.PROTECT, related_name='sesi_absensi')
    tanggal = models.DateField()
    periode = models.ForeignKey(Periode, on_delete=models.PROTECT, related_name='sesi_absensi')
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    diisi_oleh = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,     # kalau akun guru dihapus, absen tetap ada
        null=True,
        blank=True,
        related_name='sesi_absensi',
    )
    dibuat_pada = models.DateTimeField(auto_now_add=True)   # diisi otomatis saat pertama dibuat
    diubah_pada = models.DateTimeField(auto_now=True)       # diperbarui otomatis tiap disimpan

    class Meta:
        verbose_name = 'Sesi Absensi'
        verbose_name_plural = 'Sesi Absensi'
        ordering = ['-tanggal', 'kelas__nama']
        constraints = [
            # Aturan: 1 kelas hanya boleh punya 1 sesi per tanggal (anti absen dobel)
            models.UniqueConstraint(fields=['kelas', 'tanggal'], name='sesi_absensi_unik'),
        ]

    def __str__(self):
        return f'{self.kelas} - {self.tanggal:%d/%m/%Y} ({self.get_status_display()})'


# ===== TABEL BARU: KehadiranSiswa = satu "baris" per siswa di halaman absen =====
class KehadiranSiswa(models.Model):
    class Status(models.TextChoices):
        HADIR = 'H', 'Hadir'
        SAKIT = 'S', 'Sakit'
        IZIN = 'I', 'Izin'
        ALPA = 'A', 'Alpa'

    sesi = models.ForeignKey(SesiAbsensi, on_delete=models.CASCADE, related_name='kehadiran')
    siswa = models.ForeignKey(Siswa, on_delete=models.PROTECT, related_name='kehadiran')
    status = models.CharField(max_length=1, choices=Status.choices, blank=True, default='')  # '' = belum diisi

    class Meta:
        verbose_name = 'Kehadiran Siswa'
        verbose_name_plural = 'Kehadiran Siswa'
        ordering = ['siswa__nama_lengkap']
        constraints = [
            # Aturan: 1 siswa hanya muncul sekali di 1 sesi
            models.UniqueConstraint(fields=['sesi', 'siswa'], name='kehadiran_siswa_unik'),
        ]

    def __str__(self):
        return f'{self.siswa.nama_lengkap}: {self.get_status_display() or "Belum diisi"}'