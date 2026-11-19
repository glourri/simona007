# =====================================================================
# 🆕 hapus_dummy.py - HAPUS SEMUA data dummy, sisakan data asli (siswa April + kelas 6A & 6B)
#
# Cara pakai (CMD, folder simona007, Laragon nyala, venv aktif, runserver dimatikan):
#   1) COBA DULU (tidak menghapus apa pun, hanya menampilkan jumlahnya):
#        python manage.py hapus_dummy
#        python manage.py hapus_dummy --hapus-guru-dummy      (kalau guru Marvel juga mau dihapus)
#   2) Hapus sungguhan:  tambahkan --jalankan di belakangnya
#
# Dianggap DATA ASLI:  siswa dengan nomor identitas berawalan 2425- / 2526- (hasil impor April)
#                      dan kelas 6A & 6B.
# Dihapus: semua siswa lain, beserta absensi & nilainya; kelas lain (semua kelas selain 6A & 6B) beserta
#          jadwal, sesi absensi, dan penilaiannya.
# Opsi --hapus-guru-dummy: akun guru yang namanya TIDAK ada di file daftar-guru*.xlsx (folder data_april)
#          ikut dihapus (semua guru Marvel) beserta jadwal & penilaian buatan mereka. Akun ADMIN tidak pernah disentuh.
# Tidak disentuh: hari libur, periode, mata pelajaran, profil sekolah.
# Semua dalam satu transaksi: gagal di tengah = tidak ada yang berubah.
# =====================================================================
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from openpyxl import load_workbook

from absensi.models import KehadiranSiswa, SesiAbsensi
from akun.models import User
from master.models import Jadwal, Kelas, Siswa
from nilai.models import Nilai, Penilaian

KELAS_ASLI = ['6A', '6B']
# tidak ada akun guru dummy yang dipertahankan: yang tersisa hanya guru asli dari file Dapodik
GURU_DUMMY_DIPERTAHANKAN = set()
AWALAN_ASLI = ('2425-', '2526-')


class _CobaSaja(Exception):
    pass


class Command(BaseCommand):
    help = 'Hapus semua data dummy (kecuali siswa April dan kelas 6A/6B). Tanpa --jalankan = mode coba.'

    def add_arguments(self, parser):
        parser.add_argument('--jalankan', action='store_true')
        parser.add_argument('--hapus-guru-dummy', action='store_true')

    def handle(self, *args, **opsi):
        # nama guru asli dibaca dari file Dapodik (hanya kolom Nama)
        nama_asli = self._nama_guru_asli() if opsi['hapus_guru_dummy'] else None
        try:
            with transaction.atomic():
                self._hapus(nama_asli)
                if not opsi['jalankan']:
                    raise _CobaSaja()
        except _CobaSaja:
            self.stdout.write(self.style.WARNING('\nMODE COBA: tidak ada yang dihapus. Tambahkan --jalankan.'))
            return
        self.stdout.write(self.style.SUCCESS('\nSELESAI: data dummy terhapus.'))

    def _nama_guru_asli(self):
        cocok = sorted((Path(settings.BASE_DIR).parent / 'data_april').glob('daftar-guru*.xlsx'))
        if not cocok:
            raise CommandError('File daftar-guru*.xlsx tidak ada di folder data_april.')
        baris = list(load_workbook(cocok[0], data_only=True).worksheets[0].iter_rows(values_only=True))
        idx = next((i for i, r in enumerate(baris) if r and 'Nama' in r), None)
        if idx is None:
            raise CommandError('Kolom "Nama" tidak ditemukan di file guru.')
        k = baris[idx].index('Nama')
        return {str(r[k]).strip().lower() for r in baris[idx + 1:] if r[k]}

    def _lapor(self, teks, hasil):
        self.stdout.write(f'  {teks}: {hasil}')

    def _hapus(self, nama_asli):
        siswa_dummy = Siswa.objects.exclude(nis__startswith=AWALAN_ASLI[0]).exclude(nis__startswith=AWALAN_ASLI[1])
        kelas_dummy = Kelas.objects.exclude(nama__in=KELAS_ASLI)
        self.stdout.write(self.style.MIGRATE_HEADING('Yang akan dihapus:'))
        self.stdout.write(f'  siswa dummy: {siswa_dummy.count()}   kelas dummy: '
                          f'{", ".join(kelas_dummy.values_list("nama", flat=True)) or "-"}')

        # urutan penting: yang "mengikat" (PROTECT) dihapus lebih dulu
        self._lapor('kehadiran siswa dummy', KehadiranSiswa.objects.filter(siswa__in=siswa_dummy).delete()[0])
        self._lapor('nilai siswa dummy', Nilai.objects.filter(siswa__in=siswa_dummy).delete()[0])
        self._lapor('penilaian kelas dummy', Penilaian.objects.filter(kelas__in=kelas_dummy).delete()[0])
        self._lapor('sesi absensi kelas dummy', SesiAbsensi.objects.filter(kelas__in=kelas_dummy).delete()[0])
        self._lapor('jadwal kelas dummy', Jadwal.objects.filter(kelas__in=kelas_dummy).delete()[0])

        if nama_asli is not None:
            guru_dummy = [g for g in User.objects.filter(peran='guru')
                          if g.nama_lengkap.strip().lower() not in nama_asli
                          and g.username.lower() not in GURU_DUMMY_DIPERTAHANKAN]
            self.stdout.write(f'  guru dummy: {", ".join(g.nama_lengkap for g in guru_dummy) or "-"}')
            self._lapor('penilaian buatan guru dummy', Penilaian.objects.filter(dibuat_oleh__in=guru_dummy).delete()[0])
            self._lapor('jadwal guru dummy', Jadwal.objects.filter(guru__in=guru_dummy).delete()[0])
            self._lapor('akun guru dummy', User.objects.filter(pk__in=[g.pk for g in guru_dummy]).delete()[0])

        self._lapor('siswa dummy', siswa_dummy.delete()[0])
        self._lapor('kelas dummy', kelas_dummy.delete()[0])

        self.stdout.write(self.style.SUCCESS(
            f'\nSisa: {Siswa.objects.count()} siswa, {Kelas.objects.count()} kelas, '
            f'{User.objects.filter(peran="guru").count()} guru'))
