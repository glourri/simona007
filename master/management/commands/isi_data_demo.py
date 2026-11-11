# =====================================================================
# 🆕 isi_data_demo.py — PERINTAH PENGISI DATA DUMMY SIMONA 007
# Cara pakai (CMD, di folder proyek):
#     python manage.py isi_data_demo --yakin
#
# Yang dilakukan:
#   1. MENGOSONGKAN data lama: absensi, nilai, jadwal, siswa, kelas, mapel, akun guru
#      (akun ADMIN, Periode, dan Profil Sekolah TIDAK dihapus)
#   2. Membuat data baru: 8 kelas x 10 siswa, 8 guru kelas, 3 guru mapel, 8 mapel,
#      jadwal tanpa bentrok, dan contoh nilai (ada yang lengkap, ada yang belum)
# Semua nama di sini FIKTIF (data dummy), bukan data siswa asli.
# =====================================================================
import random
from datetime import date, time, timedelta
from decimal import Decimal

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from master.models import Jadwal, Kelas, MataPelajaran, Periode, Siswa
from nilai.models import Nilai, Penilaian

User = get_user_model()

PASSWORD_DEMO = 'simona007'          # password SEMUA akun guru dummy (biar gampang saat tes)

# ---------------------------------------------------------------------
# BAHAN DATA (semua fiktif)
# ---------------------------------------------------------------------
NAMA_KELAS = ['1A', '1B', '2A', '2B', '3', '4', '5', '6']

NAMA_DEPAN_L = ['Arif', 'Bima', 'Dimas', 'Fajar', 'Galih', 'Hendra', 'Ilham', 'Joko', 'Kevin', 'Lutfi',
                'Rizky', 'Satria', 'Taufik', 'Wahyu', 'Yoga', 'Zaki', 'Bayu', 'Raka', 'Naufal', 'Danu']
NAMA_DEPAN_P = ['Aulia', 'Bunga', 'Citra', 'Dewi', 'Elsa', 'Fitri', 'Gita', 'Hana', 'Intan', 'Jihan',
                'Kirana', 'Laras', 'Mega', 'Nadia', 'Putri', 'Rara', 'Salsa', 'Tiara', 'Wulan', 'Zahra']
NAMA_BELAKANG = ['Pratama', 'Saputra', 'Lestari', 'Wijaya', 'Nugraha', 'Ramadhan', 'Permata', 'Hidayat',
                 'Kusuma', 'Maharani', 'Setiawan', 'Anggraini', 'Firmansyah', 'Puspita', 'Gunawan']

# Guru kelas (wali): satu orang per kelas, urutannya sama dengan NAMA_KELAS
GURU_KELAS = ['Siti Rahmawati', 'Budi Santoso', 'Rina Marlina', 'Agus Salim', 'Dewi Kartika',
              'Hasan Basri', 'Nur Aini', 'Yusuf Hamdani']

# Guru mapel: mengajar mapel tertentu di SEMUA kelas
GURU_MAPEL = [
    # (username, nama, mapel yang diajar)
    ('guru_pai', 'Ahmad Fauzi', 'Pendidikan Agama Islam'),
    ('guru_pjok', 'Rudi Hartono', 'PJOK'),
    ('guru_inggris', 'Maya Sari', 'Bahasa Inggris'),
]

# Mapel yang diajar guru kelas. IPAS hanya untuk kelas 3 ke atas
MAPEL_GURU_KELAS = ['Pendidikan Pancasila', 'Bahasa Indonesia', 'Matematika', 'Seni Rupa']
MAPEL_IPAS = 'IPAS'

# 4 jam pelajaran per hari (jam mulai, jam selesai)
JAM = [(time(7, 30), time(8, 40)), (time(8, 40), time(9, 50)),
       (time(10, 10), time(11, 20)), (time(11, 20), time(12, 30))]
HARI = [1, 2, 3, 4, 5, 6]            # 1 = Senin ... 6 = Sabtu


class Command(BaseCommand):
    help = 'Kosongkan data lama lalu isi data dummy SIMONA 007 (kelas, siswa, guru, mapel, jadwal, nilai).'

    def add_arguments(self, parser):
        # Pengaman: tanpa --yakin, perintah menolak jalan (karena data lama akan dihapus)
        parser.add_argument('--yakin', action='store_true', help='Wajib ditulis, tanda setuju data lama dihapus.')

    def handle(self, *args, **opsi):
        if not opsi['yakin']:
            raise CommandError('Data lama akan DIHAPUS. Kalau setuju, jalankan: python manage.py isi_data_demo --yakin')

        acak = random.Random(7)       # angka acak "tetap": dijalankan berkali-kali hasilnya sama

        # transaction.atomic = semuanya berhasil, atau semuanya batal (database tidak setengah jadi)
        with transaction.atomic():
            self.kosongkan()
            periode = self.siapkan_periode()
            mapel = self.buat_mapel()
            kelas_list, wali_list = self.buat_kelas_dan_wali()
            guru_mapel = self.buat_guru_mapel(mapel)
            self.buat_siswa(kelas_list, acak)
            self.buat_jadwal(periode, kelas_list, wali_list, guru_mapel, mapel)
            self.buat_nilai(periode, acak)

        self.stdout.write(self.style.SUCCESS('\nSelesai! Data dummy berhasil dibuat.'))
        self.stdout.write(f'Password semua akun guru: {PASSWORD_DEMO}')
        self.stdout.write('Akun guru kelas : ' + ', '.join(w.username for w in wali_list))
        self.stdout.write('Akun guru mapel : ' + ', '.join(u for u, _, _ in GURU_MAPEL))

    # -----------------------------------------------------------------
    # 1. KOSONGKAN DATA LAMA (urutannya penting: yang "bergantung" dihapus duluan)
    # -----------------------------------------------------------------
    def kosongkan(self):
        # Data absensi milik Kajol (kalau app absensi ada): semua tabelnya dikosongkan dulu
        if apps.is_installed('absensi'):
            for model in apps.get_app_config('absensi').get_models():
                model.objects.all().delete()
        Nilai.objects.all().delete()
        Penilaian.objects.all().delete()
        Jadwal.objects.all().delete()
        Siswa.objects.all().delete()
        Kelas.objects.all().delete()
        MataPelajaran.objects.all().delete()
        User.objects.filter(peran='guru', is_superuser=False).delete()   # akun admin TIDAK dihapus
        self.stdout.write('1. Data lama dikosongkan (akun admin, periode, profil sekolah tetap).')

    # -----------------------------------------------------------------
    # 2. PERIODE: pakai periode aktif yang ada; kalau belum ada, buat 2025/2026 Semester 1
    # -----------------------------------------------------------------
    def siapkan_periode(self):
        periode = Periode.objects.filter(aktif=True).first()
        if periode is None:
            periode, _ = Periode.objects.get_or_create(tahun_ajaran='2025/2026', semester=1)
            Periode.objects.update(aktif=False)
            periode.aktif = True
            periode.save()
        self.stdout.write(f'2. Periode aktif: {periode}')
        return periode

    # -----------------------------------------------------------------
    # 3. MATA PELAJARAN
    # -----------------------------------------------------------------
    def buat_mapel(self):
        semua = MAPEL_GURU_KELAS + [MAPEL_IPAS] + [m for _, _, m in GURU_MAPEL]
        mapel = {nama: MataPelajaran.objects.create(nama=nama) for nama in semua}
        self.stdout.write(f'3. {len(mapel)} mata pelajaran dibuat.')
        return mapel          # dict: {'Matematika': <MataPelajaran>, ...}

    # -----------------------------------------------------------------
    # 4. KELAS + GURU KELAS (wali)
    # -----------------------------------------------------------------
    def buat_akun_guru(self, username, nama, nip):
        guru = User(username=username, nama_lengkap=nama, nip=nip, peran='guru', wajib_ganti_password=False)
        guru.set_password(PASSWORD_DEMO)          # password disimpan teracak (hash), bukan teks asli
        guru.save()
        return guru

    def buat_kelas_dan_wali(self):
        kelas_list, wali_list = [], []
        for urutan, nama_kelas in enumerate(NAMA_KELAS):
            username = 'wali' + nama_kelas.lower()                       # wali1a, wali1b, ..., wali6
            nip = f'19850101201001{urutan + 1:04d}'                      # NIP fiktif
            wali = self.buat_akun_guru(username, GURU_KELAS[urutan], nip)
            kelas = Kelas.objects.create(nama=nama_kelas, wali_kelas=wali)
            kelas_list.append(kelas)
            wali_list.append(wali)
        self.stdout.write(f'4. {len(kelas_list)} kelas + {len(wali_list)} guru kelas dibuat.')
        return kelas_list, wali_list

    # -----------------------------------------------------------------
    # 5. GURU MAPEL
    # -----------------------------------------------------------------
    def buat_guru_mapel(self, mapel):
        hasil = []
        for urutan, (username, nama, nama_mapel) in enumerate(GURU_MAPEL):
            nip = f'19900202201502{urutan + 1:04d}'
            guru = self.buat_akun_guru(username, nama, nip)
            hasil.append((guru, mapel[nama_mapel]))
        self.stdout.write(f'5. {len(hasil)} guru mapel dibuat.')
        return hasil          # list of (guru, mapel)

    # -----------------------------------------------------------------
    # 6. SISWA: 10 per kelas, nama acak dari daftar, NIS unik
    # -----------------------------------------------------------------
    def buat_siswa(self, kelas_list, acak):
        siswa_baru = []
        for nomor_kelas, kelas in enumerate(kelas_list, start=1):
            for nomor in range(1, 11):
                laki = nomor % 2 == 1                                    # selang-seling L / P
                depan = acak.choice(NAMA_DEPAN_L if laki else NAMA_DEPAN_P)
                nama = f'{depan} {acak.choice(NAMA_BELAKANG)}'
                siswa_baru.append(Siswa(
                    nis=f'2025{nomor_kelas:02d}{nomor:02d}',             # contoh: 20250103 = kelas ke-1, siswa ke-3
                    nama_lengkap=nama,
                    jenis_kelamin='L' if laki else 'P',
                    kelas=kelas,
                    aktif=True,
                ))
        Siswa.objects.bulk_create(siswa_baru)
        self.stdout.write(f'6. {len(siswa_baru)} siswa dibuat.')

    # -----------------------------------------------------------------
    # 7. JADWAL (tanpa bentrok)
    # Guru mapel: kelas ke-c diajar hari ke-(c % 6), jam ke-(s + c // 6) -> tidak pernah dobel waktu.
    # Sisa jam di tiap kelas diisi mapel guru kelas secara bergiliran.
    # -----------------------------------------------------------------
    def buat_jadwal(self, periode, kelas_list, wali_list, guru_mapel, mapel):
        jadwal_baru = []
        for c, (kelas, wali) in enumerate(zip(kelas_list, wali_list)):
            terpakai = set()                                             # (hari, jam) yang sudah terisi di kelas ini
            for s, (guru, mp) in enumerate(guru_mapel):
                hari = HARI[c % 6]
                jam = (s + c // 6) % len(JAM)
                terpakai.add((hari, jam))
                jadwal_baru.append(Jadwal(periode=periode, guru=guru, kelas=kelas, mata_pelajaran=mp,
                                          hari=hari, jam_mulai=JAM[jam][0], jam_selesai=JAM[jam][1]))

            mapel_wali = MAPEL_GURU_KELAS + ([MAPEL_IPAS] if kelas.nama[0] in '3456' else [])
            giliran = 0
            for hari in HARI:
                for jam in range(len(JAM)):
                    if (hari, jam) in terpakai:
                        continue
                    mp = mapel[mapel_wali[giliran % len(mapel_wali)]]
                    giliran += 1
                    jadwal_baru.append(Jadwal(periode=periode, guru=wali, kelas=kelas, mata_pelajaran=mp,
                                              hari=hari, jam_mulai=JAM[jam][0], jam_selesai=JAM[jam][1]))
        Jadwal.objects.bulk_create(jadwal_baru)
        self.stdout.write(f'7. {len(jadwal_baru)} jadwal dibuat (tanpa bentrok).')

    # -----------------------------------------------------------------
    # 8. NILAI CONTOH
    # Sengaja dibuat bervariasi supaya status "Lengkap" dan "Belum lengkap" sama-sama terlihat:
    #   - Bahasa Inggris : ASAS belum dibuat di semua kelas            -> Belum lengkap
    #   - PAI            : 2 siswa per kelas belum diberi nilai ASAS   -> sebagian Belum lengkap
    #   - IPAS kelas 3   : ASAS belum dibuat                           -> Belum lengkap
    #   - Mapel lain     : lengkap (ST Bab 1-3, ASTS, ASAS)
    #   - Matematika     : + 2 kolom nilai harian (riwayat)
    # -----------------------------------------------------------------
    def buat_nilai(self, periode, acak):
        hari_ini = date.today()
        nilai_baru = []
        jumlah_kolom = 0

        # Ambil pasangan (kelas, mapel, guru) dari jadwal, masing-masing sekali saja
        pasangan = {}
        for j in Jadwal.objects.filter(periode=periode).select_related('kelas', 'mata_pelajaran', 'guru'):
            pasangan[(j.kelas_id, j.mata_pelajaran_id)] = j

        for j in pasangan.values():
            kelas, mp, guru = j.kelas, j.mata_pelajaran, j.guru
            siswa_list = list(kelas.siswa.all().order_by('nis'))

            # Daftar kolom yang dibuat: (jenis, bab, tanggal)
            kolom = [
                (Penilaian.Jenis.ST, 1, hari_ini - timedelta(days=60)),
                (Penilaian.Jenis.ST, 2, hari_ini - timedelta(days=45)),
                (Penilaian.Jenis.ST, 3, hari_ini - timedelta(days=30)),
                (Penilaian.Jenis.ASTS, None, hari_ini - timedelta(days=40)),
            ]
            tanpa_asas = mp.nama == 'Bahasa Inggris' or (mp.nama == MAPEL_IPAS and kelas.nama == '3')
            if not tanpa_asas:
                kolom.append((Penilaian.Jenis.ASAS, None, hari_ini - timedelta(days=7)))
            if mp.nama == 'Matematika':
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
                    # PAI: 2 siswa terakhir belum punya nilai ASAS
                    if mp.nama == 'Pendidikan Agama Islam' and jenis == Penilaian.Jenis.ASAS and urutan >= 8:
                        continue
                    nilai_baru.append(Nilai(penilaian=penilaian, siswa=siswa,
                                            angka=Decimal(acak.randint(65, 98))))
        Nilai.objects.bulk_create(nilai_baru)
        self.stdout.write(f'8. {jumlah_kolom} kolom penilaian + {len(nilai_baru)} nilai dibuat.')