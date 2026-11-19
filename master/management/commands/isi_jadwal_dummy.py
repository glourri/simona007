# =====================================================================
# 🆕 isi_jadwal_dummy.py - Buat JADWAL DUMMY kelas 6A dan 6B, Senin - Sabtu
#
# Cara pakai (CMD, folder simona007, Laragon nyala, venv aktif):
#   1) COBA DULU:   python manage.py isi_jadwal_dummy
#   2) Simpan:      python manage.py isi_jadwal_dummy --jalankan
#
# Memakai GURU ASLI (akun hasil impor_guru_asli). Pembagian siapa wali kelas / guru mapel di bawah
# (WALI dan PEMILIK_MAPEL) HANYA PLACEHOLDER untuk demo - data aslinya tidak ada di file Dapodik.
# Ganti username-nya sesuai keadaan sebenarnya kalau sudah tahu. Username = nama depan huruf kecil.
# Urutan jalan: impor_guru_asli -> hapus_dummy -> isi_jadwal_dummy.
# Yang dibuat:
#   - Senin-Jumat 4 jam pelajaran per hari, Sabtu 3 jam = 23 jam per kelas, TANPA bentrok guru antar kelas
#   - jam Sabtu & mapelnya CONTOH (data aslinya belum diketahui) - ganti di JADWAL kalau sudah tahu
#   - wali kelas mengajar Pancasila, B. Indonesia, Matematika, IPAS, Seni Rupa di kelasnya
#   - guru PAI / PJOK / B. Inggris masing-masing 2 jam per minggu per kelas
#   - wali kelas 6A dan 6B diatur ulang sesuai WALI di bawah
#   - jadwal dibuat HANYA untuk periode aktif (total 40 baris); jadwal 6A/6B di periode lain dihapus
# Aman dijalankan ulang: jadwal lama kelas 6A/6B diganti, bukan digandakan.
# Kalau periode aktif diganti, jalankan skrip ini lagi supaya jadwal pindah ke periode aktif yang baru.
# =====================================================================
from datetime import time

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from akun.models import User
from master.models import Jadwal, Kelas, MataPelajaran, Periode

# 4 jam pelajaran per hari (jam mulai, jam selesai)
JAM = [(time(7, 30), time(8, 40)), (time(8, 40), time(9, 50)),
       (time(10, 10), time(11, 20)), (time(11, 20), time(12, 30))]

# kode singkat -> (nama mapel, 'wali' = guru kelas / kode guru mapel khusus)
MAPEL = {
    'PP':   ('Pendidikan Pancasila', 'wali'),
    'BI':   ('Bahasa Indonesia', 'wali'),
    'MTK':  ('Matematika', 'wali'),
    'IPAS': ('IPAS', 'wali'),
    'SR':   ('Seni Rupa', 'wali'),
    'PAI':  ('Pendidikan Agama Islam', 'PAI'),
    'PJOK': ('PJOK', 'PJOK'),
    'ING':  ('Bahasa Inggris', 'ING'),
}

# baris = Senin..Sabtu (Sabtu hanya 3 jam), kolom = jam ke-1..4. Disusun supaya guru mapel tidak mengajar
# di dua kelas pada jam yang sama.
JADWAL = {
    '6A': [['BI', 'BI', 'MTK', 'MTK'],
           ['PAI', 'PAI', 'IPAS', 'IPAS'],
           ['PP', 'PP', 'BI', 'MTK'],
           ['IPAS', 'SR', 'PJOK', 'PJOK'],
           ['ING', 'ING', 'BI', 'MTK'],
           ['PJOK', 'SR', 'IPAS']],
    '6B': [['PAI', 'PAI', 'BI', 'BI'],
           ['BI', 'MTK', 'IPAS', 'IPAS'],
           ['MTK', 'MTK', 'PP', 'PP'],
           ['PJOK', 'PJOK', 'IPAS', 'SR'],
           ['MTK', 'BI', 'ING', 'ING'],
           ['SR', 'PJOK', 'IPAS']],
}
# PLACEHOLDER (ganti sesuai kenyataan): wali kelas tiap kelas dan guru pengampu mapel khusus
WALI = {'6A': 'jumiati', '6B': 'supariah'}
PEMILIK_MAPEL = {'PAI': 'rusliansyah', 'PJOK': 'ahmad', 'ING': 'raudah'}


class _CobaSaja(Exception):
    pass


class Command(BaseCommand):
    help = 'Buat jadwal dummy kelas 6A dan 6B (Senin-Sabtu). Tanpa --jalankan = mode coba.'

    def add_arguments(self, parser):
        parser.add_argument('--jalankan', action='store_true')

    def handle(self, *args, **opsi):
        try:
            with transaction.atomic():
                self._buat()
                if not opsi['jalankan']:
                    raise _CobaSaja()
        except _CobaSaja:
            self.stdout.write(self.style.WARNING('\nMODE COBA: tidak ada yang disimpan. Tambahkan --jalankan.'))
            return
        self.stdout.write(self.style.SUCCESS('\nSELESAI: jadwal dummy tersimpan.'))

    def _guru(self, username):
        """Cari akun guru asli dari username; kalau tidak ada, berhenti dengan petunjuk."""
        akun = User.objects.filter(username__iexact=username, peran='guru').first()
        if akun is None:
            raise CommandError(f'Akun guru "{username}" tidak ada. Jalankan impor_guru_asli --jalankan dulu, '
                               f'atau ganti username di WALI / PEMILIK_MAPEL pada file ini.')
        return akun

    def _buat(self):
        periode_semua = list(Periode.objects.filter(aktif=True))
        if not periode_semua:
            raise CommandError('Belum ada periode aktif. Atur dulu di menu Pengaturan.')
        mapel = {kode: MataPelajaran.objects.get_or_create(nama=nama)[0] for kode, (nama, _) in MAPEL.items()}
        guru_mapel = {kode: self._guru(pemilik) for kode, pemilik in PEMILIK_MAPEL.items()}

        for kode, akun in guru_mapel.items():
            self.stdout.write(f'  guru {MAPEL[kode][0]}: {akun.nama_lengkap}')
        for nama_kelas, pekan in JADWAL.items():
            kelas = Kelas.objects.get_or_create(nama=nama_kelas)[0]
            wali = self._guru(WALI[nama_kelas])
            kelas.wali_kelas = wali
            kelas.save()
            Jadwal.objects.filter(kelas=kelas).delete()                            # bersihkan semua periode, aman diulang
            for periode in periode_semua:
                baris = []
                for hari, hari_ini in enumerate(pekan, start=1):                   # 1 = Senin ... 6 = Sabtu
                    for (mulai, selesai), kode in zip(JAM, hari_ini):
                        guru = wali if kode not in guru_mapel else guru_mapel[kode]
                        baris.append(Jadwal(periode=periode, guru=guru, kelas=kelas, mata_pelajaran=mapel[kode],
                                            hari=hari, jam_mulai=mulai, jam_selesai=selesai))
                Jadwal.objects.bulk_create(baris)
            self.stdout.write(f'  kelas {nama_kelas}: wali kelas {wali.nama_lengkap}, '
                              f'{sum(len(h) for h in pekan)} jam/pekan, periode {periode_semua[0]}')

        # pemeriksaan: tidak boleh ada guru yang mengajar dua kelas pada jam yang sama
        for periode in periode_semua:
            terpakai = set()
            for j in Jadwal.objects.filter(periode=periode, kelas__nama__in=JADWAL.keys()):
                kunci = (j.guru_id, j.hari, j.jam_mulai)
                if kunci in terpakai:
                    raise CommandError(f'Bentrok guru {j.guru} di {j}')
                terpakai.add(kunci)
        self.stdout.write(self.style.SUCCESS('  pemeriksaan bentrok guru: aman'))
