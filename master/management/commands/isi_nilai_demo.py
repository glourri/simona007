# =====================================================================
# 🆕 isi_nilai_demo.py — ISI NILAI CONTOH SAJA (absensi & data lain TIDAK disentuh)
# Cara pakai (CMD, di folder proyek, Laragon nyala):
#     python manage.py isi_nilai_demo            -> isi nilai untuk kelas+mapel yang BELUM punya nilai
#     python manage.py isi_nilai_demo --ganti    -> hapus SEMUA nilai lama dulu, lalu isi ulang
#
# Sumber data: tabel Jadwal di periode aktif.
#   Setiap pasangan (kelas, mapel) di jadwal -> dibuatkan kolom ST Bab 1-3, ASTS, ASAS (+ Harian utk Matematika)
#   dan nilai acak 65-98 untuk semua siswa aktif di kelas itu.
# Siswa, kelas, guru, jadwal, absensi -> TIDAK diubah sama sekali.
# =====================================================================
import random
from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from master.models import Jadwal, Periode
from nilai.models import Nilai, Penilaian


class Command(BaseCommand):
    help = 'Isi nilai contoh berdasarkan jadwal periode aktif. Data absensi tidak disentuh.'

    def add_arguments(self, parser):
        # --ganti: hapus semua nilai lama dulu (hanya tabel nilai, bukan absensi)
        parser.add_argument('--ganti', action='store_true', help='Hapus semua nilai lama dulu, lalu isi ulang.')

    def handle(self, *args, **opsi):
        periode = Periode.objects.filter(aktif=True).first()
        if periode is None:
            raise CommandError('Belum ada periode aktif. Atur dulu di menu Pengaturan.')

        # Ambil pasangan (kelas, mapel) dari jadwal, masing-masing sekali saja
        pasangan = {}
        for j in Jadwal.objects.filter(periode=periode).select_related('kelas', 'mata_pelajaran', 'guru'):
            pasangan[(j.kelas_id, j.mata_pelajaran_id)] = j
        if not pasangan:
            raise CommandError(f'Belum ada jadwal di periode {periode}. Isi dulu di Data Master > Jadwal.')

        acak = random.Random(7)          # angka acak "tetap": hasil sama tiap dijalankan
        hari_ini = date.today()

        with transaction.atomic():       # berhasil semua, atau batal semua
            if opsi['ganti']:
                Nilai.objects.filter(penilaian__periode=periode).delete()
                Penilaian.objects.filter(periode=periode).delete()
                self.stdout.write('Nilai lama di periode aktif dihapus.')

            jumlah_kolom = jumlah_nilai = dilewati = 0
            nilai_baru = []
            for j in pasangan.values():
                kelas, mp, guru = j.kelas, j.mata_pelajaran, j.guru

                # Kelas+mapel yang SUDAH punya penilaian dilewati, supaya nilai asli tidak tertimpa
                if Penilaian.objects.filter(periode=periode, kelas=kelas, mata_pelajaran=mp).exists():
                    dilewati += 1
                    continue

                siswa_list = list(kelas.siswa.filter(aktif=True).order_by('nama_lengkap'))
                if not siswa_list:
                    continue

                # Kolom yang dibuat: (jenis, bab, tanggal)
                kolom = [
                    (Penilaian.Jenis.ST, 1, hari_ini - timedelta(days=60)),
                    (Penilaian.Jenis.ST, 2, hari_ini - timedelta(days=45)),
                    (Penilaian.Jenis.ST, 3, hari_ini - timedelta(days=30)),
                    (Penilaian.Jenis.ASTS, None, hari_ini - timedelta(days=40)),
                ]
                # Variasi: B. Inggris belum ada ASAS -> status "Belum lengkap"
                if 'inggris' not in mp.nama.lower():
                    kolom.append((Penilaian.Jenis.ASAS, None, hari_ini - timedelta(days=7)))
                if 'matematika' in mp.nama.lower():
                    kolom.append((Penilaian.Jenis.HARIAN, None, hari_ini - timedelta(days=20)))
                    kolom.append((Penilaian.Jenis.HARIAN, None, hari_ini - timedelta(days=10)))

                for jenis, bab, tanggal in kolom:
                    penilaian = Penilaian.objects.create(
                        periode=periode, kelas=kelas, mata_pelajaran=mp, jenis=jenis, bab=bab,
                        catatan='Latihan' if jenis == Penilaian.Jenis.HARIAN else '',
                        tanggal=tanggal, dibuat_oleh=guru,
                    )
                    jumlah_kolom += 1
                    for urutan, siswa in enumerate(siswa_list):
                        # Variasi: di mapel agama, 2 siswa terakhir belum punya nilai ASAS
                        if 'agama' in mp.nama.lower() and jenis == Penilaian.Jenis.ASAS and urutan >= len(siswa_list) - 2:
                            continue
                        nilai_baru.append(Nilai(penilaian=penilaian, siswa=siswa, angka=Decimal(acak.randint(65, 98))))

            Nilai.objects.bulk_create(nilai_baru)
            jumlah_nilai = len(nilai_baru)

        self.stdout.write(self.style.SUCCESS(
            f'Selesai! {jumlah_kolom} kolom penilaian + {jumlah_nilai} nilai dibuat. '
            f'{dilewati} kelas+mapel dilewati karena sudah punya nilai.'
        ))