# =====================================================================
# 🆕 impor_data_april.py - MASUKKAN data absen punya April ke SIMONA
#
# Cara pakai (CMD, di folder proyek simona007, Laragon nyala, venv aktif):
#   1) COBA DULU (tidak ada yang disimpan, cuma menampilkan apa yang akan terjadi):
#        python manage.py impor_data_april --hapus-dummy
#   2) Kalau hasilnya sudah sesuai, jalankan sungguhan:
#        python manage.py impor_data_april --hapus-dummy --jalankan
#
# Yang dilakukan:
#   - angkatan 2024/2025 (21 siswa) -> kelas 6A, angkatan 2025/2026 (34 siswa) -> kelas 6B
#   - --hapus-dummy: siswa lama di kelas 6A & 6B beserta absensi & nilainya DIHAPUS (kelas lain tidak disentuh)
#   - bikin Periode, Siswa, Sesi Absensi (status Selesai), Kehadiran, dan Hari Libur
#   - semuanya dalam satu transaksi: kalau ada yang gagal, tidak ada yang tersimpan
# Yang TIDAK disentuh: wali kelas, guru, jadwal, kelas lain, pengaturan periode aktif.
# File Excel dibaca dari folder  ..\data_april  (sejajar dengan folder simona007).
# =====================================================================
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from absensi.impor_april import baca_absen, gabung_libur
from absensi.models import HariLibur, KehadiranSiswa, SesiAbsensi
from master.models import Kelas, Periode, Siswa
from nilai.models import Nilai, Penilaian

# satu baris = satu angkatan. 'kode' jadi awalan NIS buatan (mis. 2425-S01) supaya tidak kembar antar angkatan
DAFTAR = [
    {'file': 'data absen 24_25.xlsx', 'tahun': '2024/2025', 'kelas': '6A', 'kode': '2425'},
    {'file': 'data absen 25_26.xlsx', 'tahun': '2025/2026', 'kelas': '6B', 'kode': '2526'},
]
# koreksi jenis kelamin: di buku absen asli (foto) tertulis P, di file Excel tertulis L
KOREKSI_JK = {'Nur Hafisah Fairus': 'P'}
KET_LIBUR = 'Libur (sesuai buku absensi)'


class _CobaSaja(Exception):
    """Dipakai untuk membatalkan transaksi pada mode coba."""


class Command(BaseCommand):
    help = 'Masukkan data absen April (kelas 6A dan 6B) ke SIMONA. Tanpa --jalankan hanya mode coba.'

    def add_arguments(self, parser):
        parser.add_argument('--jalankan', action='store_true', help='Simpan sungguhan (tanpa ini = mode coba).')
        parser.add_argument('--hapus-dummy', action='store_true',
                            help='Hapus siswa lama (beserta absensi & nilainya) di kelas 6A dan 6B.')
        parser.add_argument('--folder', default='', help='Folder file Excel (bawaan: ..\\data_april).')

    def handle(self, *args, **opsi):
        folder = Path(opsi['folder']) if opsi['folder'] else Path(settings.BASE_DIR).parent / 'data_april'

        # 1) baca semua file DULU. Kalau ada yang janggal, berhenti sebelum menyentuh database.
        data = {}
        for item in DAFTAR:
            path = folder / item['file']
            if not path.exists():
                raise CommandError(f'File tidak ditemukan: {path}')
            try:
                data[item['kode']] = baca_absen(path)
            except ValueError as err:
                raise CommandError(f'{item["file"]}: {err}')

        # 2) proses di dalam satu transaksi
        try:
            with transaction.atomic():
                for item in DAFTAR:
                    self._proses(item, data[item['kode']], opsi['hapus_dummy'])
                if not opsi['jalankan']:
                    raise _CobaSaja()
        except _CobaSaja:
            self.stdout.write(self.style.WARNING(
                '\nMODE COBA: tidak ada yang disimpan. Kalau sudah sesuai, jalankan lagi dengan --jalankan.'))
            return
        self.stdout.write(self.style.SUCCESS('\nSELESAI: data tersimpan.'))

    # ===== FUNGSI BARU: proses satu angkatan =====
    def _proses(self, item, hasil, hapus_dummy):
        kode, tahun = item['kode'], item['tahun']
        self.stdout.write(self.style.MIGRATE_HEADING(f'\n== Angkatan {tahun} -> kelas {item["kelas"]} =='))
        for teks in hasil['catatan']:
            self.stdout.write(f'  catatan: {teks}')

        kelas, _ = Kelas.objects.get_or_create(nama=item['kelas'])

        # --- 🆕 kalau angkatan ini pernah terimpor ke kelas lain (mis. dulu salah masuk 5A), bersihkan sesinya ---
        # (siswanya otomatis dipindah ke kelas yang benar oleh update_or_create di bawah)
        id_sesi_salah = list(SesiAbsensi.objects.exclude(kelas=kelas)
                             .filter(kehadiran__siswa__nis__startswith=kode + '-')
                             .values_list('pk', flat=True).distinct())
        if id_sesi_salah:
            self.stdout.write(f'  pindah kelas: {len(id_sesi_salah)} sesi absensi angkatan ini di kelas lain dibersihkan')
            SesiAbsensi.objects.filter(pk__in=id_sesi_salah).delete()

        # --- siswa lama (dummy) di kelas ini ---
        lama = Siswa.objects.filter(kelas=kelas).exclude(nis__startswith=kode + '-')
        if lama.exists():
            if not hapus_dummy:
                raise CommandError(
                    f'Kelas {kelas.nama} masih berisi {lama.count()} siswa lama. '
                    f'Jalankan dengan --hapus-dummy kalau memang mau dihapus.')
            n_nilai = Nilai.objects.filter(siswa__in=lama).count()
            n_hadir = KehadiranSiswa.objects.filter(sesi__kelas=kelas).count()
            n_sesi = SesiAbsensi.objects.filter(kelas=kelas).count()
            self.stdout.write(f'  hapus: {lama.count()} siswa lama, {n_sesi} sesi absensi '
                              f'({n_hadir} baris kehadiran), {n_nilai} nilai')
            Penilaian.objects.filter(kelas=kelas).delete()          # nilai ikut terhapus (CASCADE)
            Nilai.objects.filter(siswa__in=lama).delete()
            SesiAbsensi.objects.filter(kelas=kelas).delete()        # kehadiran ikut terhapus (CASCADE)
            lama.delete()

        # --- periode (tidak mengubah periode aktif) ---
        periode = {}
        for semester in (1, 2):
            periode[semester], _ = Periode.objects.get_or_create(tahun_ajaran=tahun, semester=semester)

        # --- siswa baru (kalau dijalankan ulang, diperbarui bukan digandakan) ---
        peta_siswa = {}
        for s in hasil['siswa']:
            jk = KOREKSI_JK.get(s['nama'], s['jk'])
            if jk != s['jk']:
                self.stdout.write(f'  koreksi: {s["nama"]} dari {s["jk"]} jadi {jk} (sesuai buku asli)')
            peta_siswa[s['no']], _ = Siswa.objects.update_or_create(
                nis=f'{kode}-{s["no"]}',
                defaults={'nama_lengkap': s['nama'], 'jenis_kelamin': jk, 'kelas': kelas, 'aktif': True},
            )
        self.stdout.write(f'  siswa: {len(peta_siswa)}')

        # --- sesi absensi + kehadiran ---
        tanggal_semua = list(hasil['hari'])
        SesiAbsensi.objects.filter(kelas=kelas, tanggal__in=tanggal_semua).delete()   # aman dijalankan ulang
        SesiAbsensi.objects.bulk_create([
            SesiAbsensi(kelas=kelas, tanggal=t, periode=periode[1 if t.month >= 7 else 2],
                        status=SesiAbsensi.Status.SELESAI)
            for t in tanggal_semua
        ])
        sesi_per_tanggal = {s.tanggal: s for s in SesiAbsensi.objects.filter(kelas=kelas, tanggal__in=tanggal_semua)}
        baris = [
            KehadiranSiswa(sesi=sesi_per_tanggal[t], siswa=peta_siswa[no], status=status)
            for t, per_siswa in hasil['hari'].items() for no, status in per_siswa.items()
        ]
        KehadiranSiswa.objects.bulk_create(baris, batch_size=2000)

        # --- hari libur (sekali per rentang) ---
        rentang = gabung_libur(hasil['libur'])
        baru = 0
        for mulai, selesai in rentang:
            _, dibuat = HariLibur.objects.get_or_create(
                tanggal_mulai=mulai, tanggal_selesai=selesai, defaults={'keterangan': KET_LIBUR})
            baru += dibuat
        self.stdout.write(f'  sesi absensi: {len(tanggal_semua)} hari sekolah, kehadiran: {len(baris)} baris, '
                          f'hari libur: {baru} rentang baru')

        # --- pemeriksaan: total H/S/I/A di database harus sama dengan di file ---
        dari_file = {k: 0 for k in 'HSIA'}
        for per_siswa in hasil['hari'].values():
            for status in per_siswa.values():
                dari_file[status] += 1
        dari_db = {k: KehadiranSiswa.objects.filter(sesi__kelas=kelas, sesi__tanggal__in=tanggal_semua,
                                                     status=k).count() for k in 'HSIA'}
        if dari_file != dari_db:
            raise CommandError(f'Total tidak cocok! file={dari_file} database={dari_db}')
        total = sum(dari_db.values())
        self.stdout.write(self.style.SUCCESS(
            f'  cocok dengan file: H={dari_db["H"]} S={dari_db["S"]} I={dari_db["I"]} A={dari_db["A"]} '
            f'(hadir {dari_db["H"] * 100 / total:.1f}%)'))
