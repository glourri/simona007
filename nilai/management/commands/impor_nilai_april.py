# =====================================================================
# 🆕 impor_nilai_april.py - MASUKKAN nilai punya April ke SIMONA
#
# Cara pakai (CMD, di folder proyek simona007, Laragon nyala, venv aktif):
#   1) COBA DULU (tidak ada yang disimpan, cuma menampilkan apa yang akan terjadi):
#        python manage.py impor_nilai_april
#   2) Kalau hasilnya sudah sesuai, jalankan sungguhan:
#        python manage.py impor_nilai_april --jalankan
#
# Yang dilakukan:
#   - 2024/2025 Sem 1 & 2 -> kelas 6A (siswa NIS 2425-Sxx), 2025/2026 Sem 1 & 2 -> kelas 6B (NIS 2526-Sxx)
#   - kolom TP -> nilai ST, kolom ASTS -> ASTS/PTS, kolom ASAS -> ASAS/AAS
#   - kolom Rapor tidak dimasukkan sebagai nilai akhir (SIMONA menghitung sendiri);
#     khusus file tanpa kolom TP (2025/2026) Rapor dipakai mengisi 1 kolom ST supaya nilai akhir bisa terhitung
#   - Mulok -> mapel "Muatan Lokal" dan Koding -> mapel "Koding": dibuat otomatis di Data Master kalau belum ada
#   - aman dijalankan ulang: nilai ST/ASTS/ASAS lama di kelas+mapel+periode yang sama diganti
#   - semuanya dalam satu transaksi: kalau ada yang gagal, tidak ada yang tersimpan
# Yang TIDAK disentuh: absensi, guru, jadwal, periode aktif, nilai harian.
# File Excel dibaca dari  ..\deploy_dashboard_v2\deploy_dashboard_v2\data  (sejajar dengan folder simona007).
# =====================================================================
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from akun.models import User
from master.models import Kelas, MataPelajaran, Periode, Siswa
from nilai.impor_april import baca_nilai
from nilai.models import Nilai, Penilaian

# satu baris = satu file semester
DAFTAR = [
    {'file': 'Nilai_2024_2025_S1.xlsx', 'tahun': '2024/2025', 'semester': 1, 'kelas': '6A', 'kode': '2425'},
    {'file': 'Nilai_2024_2025_S2.xlsx', 'tahun': '2024/2025', 'semester': 2, 'kelas': '6A', 'kode': '2425'},
    {'file': 'Nilai_2025_2026_S1.xlsx', 'tahun': '2025/2026', 'semester': 1, 'kelas': '6B', 'kode': '2526'},
    {'file': 'Nilai_2025_2026_S2.xlsx', 'tahun': '2025/2026', 'semester': 2, 'kelas': '6B', 'kode': '2526'},
]


class _CobaSaja(Exception):
    """Dipakai untuk membatalkan transaksi pada mode coba."""


class Command(BaseCommand):
    help = 'Masukkan nilai April (kelas 6A dan 6B) ke SIMONA. Tanpa --jalankan hanya mode coba.'

    def add_arguments(self, parser):
        parser.add_argument('--jalankan', action='store_true', help='Simpan sungguhan (tanpa ini = mode coba).')
        parser.add_argument('--folder', default='', help='Folder file Excel nilai.')

    def handle(self, *args, **opsi):
        folder = (Path(opsi['folder']) if opsi['folder']
                  else Path(settings.BASE_DIR).parent / 'deploy_dashboard_v2' / 'deploy_dashboard_v2' / 'data')

        # 1) baca semua file DULU. Kalau ada yang janggal, berhenti sebelum menyentuh database.
        data = {}
        for item in DAFTAR:
            path = folder / item['file']
            if not path.exists():
                raise CommandError(f'File tidak ditemukan: {path}')
            try:
                data[item['file']] = baca_nilai(path)
            except ValueError as err:
                raise CommandError(str(err))

        # pemilik data nilai (kolom wajib di tabel penilaian): pakai akun admin pertama
        admin = User.objects.filter(peran='admin').order_by('id').first()
        if admin is None:
            raise CommandError('Akun admin tidak ditemukan.')

        # 2) proses di dalam satu transaksi
        try:
            with transaction.atomic():
                for item in DAFTAR:
                    self._proses(item, data[item['file']], admin)
                if not opsi['jalankan']:
                    raise _CobaSaja()
        except _CobaSaja:
            self.stdout.write(self.style.WARNING(
                '\nMODE COBA: tidak ada yang disimpan. Kalau sudah sesuai, jalankan lagi dengan --jalankan.'))
            return
        self.stdout.write(self.style.SUCCESS('\nSELESAI: nilai tersimpan.'))

    # ===== FUNGSI BARU: proses satu file semester =====
    def _proses(self, item, hasil, admin):
        tahun, semester, kode = item['tahun'], item['semester'], item['kode']
        self.stdout.write(self.style.MIGRATE_HEADING(f'\n== {tahun} Semester {semester} -> kelas {item["kelas"]} =='))
        if hasil['dilewati']:
            self.stdout.write(f'  dilewati (tidak dikenali): {", ".join(hasil["dilewati"])}')
        for teks in hasil['catatan']:
            self.stdout.write(self.style.WARNING(f'  catatan: {teks}'))

        try:
            kelas = Kelas.objects.get(nama=item['kelas'])
            periode = Periode.objects.get(tahun_ajaran=tahun, semester=semester)
        except (Kelas.DoesNotExist, Periode.DoesNotExist):
            raise CommandError(f'Kelas {item["kelas"]} atau periode {tahun} Sem {semester} belum ada. '
                               f'Jalankan impor_data_april dulu.')
        # tanggal penilaian: akhir semester (hanya untuk urutan tampilan)
        tahun_awal, tahun_akhir = (int(x) for x in tahun.split('/'))
        tanggal = date(tahun_awal, 12, 15) if semester == 1 else date(tahun_akhir, 6, 15)

        siswa_per_nis = {s.nis: s for s in Siswa.objects.filter(nis__startswith=kode + '-')}
        total_nilai = 0
        for mapel_data in hasil['mapel']:
            mapel, baru = MataPelajaran.objects.get_or_create(nama=mapel_data['nama'])
            if baru:
                self.stdout.write(self.style.WARNING(f'  mapel baru ditambahkan ke Data Master: {mapel.nama}'))

            # bersihkan nilai ST/ASTS/ASAS lama di kelas+mapel+periode ini (nilai harian tidak disentuh)
            Penilaian.objects.filter(periode=periode, kelas=kelas, mata_pelajaran=mapel).exclude(
                jenis=Penilaian.Jenis.HARIAN).delete()

            # kolom penilaian: ST per TP, lalu ASTS, lalu ASAS
            # file tanpa kolom TP (angkatan 2025/2026): sediakan 1 kolom ST yang diisi dari kolom Rapor April
            st_dari_rapor = not mapel_data['kolom_st']
            daftar_st = [(1, '')] if st_dari_rapor else mapel_data['kolom_st']
            kolom = []
            for bab, label in daftar_st:
                kolom.append(Penilaian(periode=periode, kelas=kelas, mata_pelajaran=mapel, jenis=Penilaian.Jenis.ST,
                                       bab=bab, catatan=label, tanggal=tanggal, dibuat_oleh=admin))
            kolom.append(Penilaian(periode=periode, kelas=kelas, mata_pelajaran=mapel, jenis=Penilaian.Jenis.ASTS,
                                   tanggal=tanggal, dibuat_oleh=admin))
            kolom.append(Penilaian(periode=periode, kelas=kelas, mata_pelajaran=mapel, jenis=Penilaian.Jenis.ASAS,
                                   tanggal=tanggal, dibuat_oleh=admin))
            Penilaian.objects.bulk_create(kolom)
            tersimpan = list(Penilaian.objects.filter(periode=periode, kelas=kelas, mata_pelajaran=mapel)
                             .exclude(jenis=Penilaian.Jenis.HARIAN))
            kolom_st = {p.bab: p for p in tersimpan if p.jenis == Penilaian.Jenis.ST}
            kolom_asts = next(p for p in tersimpan if p.jenis == Penilaian.Jenis.ASTS)
            kolom_asas = next(p for p in tersimpan if p.jenis == Penilaian.Jenis.ASAS)

            baris_nilai = []
            for b in mapel_data['baris']:
                siswa = siswa_per_nis.get(f'{kode}-{b["no"]}')
                if siswa is None:
                    raise CommandError(f'{mapel_data["nama"]}: siswa {b["nama"]} (No {b["no"]}) tidak ada di SIMONA.')
                nilai_st = [b['rapor']] if st_dari_rapor else b['st']
                for (bab, _), angka in zip(daftar_st, nilai_st):
                    if angka is not None:
                        baris_nilai.append(Nilai(penilaian=kolom_st[bab], siswa=siswa, angka=angka))
                if b['asts'] is not None:
                    baris_nilai.append(Nilai(penilaian=kolom_asts, siswa=siswa, angka=b['asts']))
                if b['asas'] is not None:
                    baris_nilai.append(Nilai(penilaian=kolom_asas, siswa=siswa, angka=b['asas']))
            Nilai.objects.bulk_create(baris_nilai, batch_size=2000)
            total_nilai += len(baris_nilai)
            self.stdout.write(f'  {mapel_data["nama"]}: {len(mapel_data["baris"])} siswa, '
                              f'{len(daftar_st)} kolom ST' + (' (diisi dari Rapor)' if st_dari_rapor else '') + f' + ASTS + ASAS, {len(baris_nilai)} nilai')
        self.stdout.write(f'  total {total_nilai} nilai')
