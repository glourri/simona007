# =====================================================================
# 🆕 isi_semester_aktif.py - ISI semester AKTIF dengan data April (absensi + nilai + jadwal)
#
# Tujuan: waktu login sebagai guru/admin, kehadiran harian dan nilai sudah terisi di semester aktif
# (bukan kosong), supaya saat expo tidak perlu input manual.
#
# Cara pakai (CMD, folder simona007, Laragon nyala, venv aktif):
#   1) COBA DULU (tidak ada yang disimpan):   python manage.py isi_semester_aktif
#   2) Simpan sungguhan:                       python manage.py isi_semester_aktif --jalankan
#
# Yang dilakukan (hanya di PERIODE AKTIF, semuanya satu transaksi):
#   - ABSENSI: hari sekolah semester 1 angkatan 2024/2025 (6A) dan 2025/2026 (6B) disalin ke hari sekolah
#     di semester aktif (urutan hari sama, dari 13 Juli sampai KEMARIN). Tanggal yang libur atau sudah
#     punya absen dilewati. Hari ini dibiarkan kosong supaya guru masih bisa mencoba mengisi.
#   - NILAI: nilai ST/ASTS/ASAS semester 1 angkatan yang sama disalin ke semester aktif.
#   - JADWAL: Muatan Lokal (6A dan 6B) dan Koding (6B) ditambahkan ke jadwal kalau belum ada.
#     Guru pengampunya PLACEHOLDER untuk demo (data aslinya tidak ada): ganti di Data Master kalau sudah tahu.
# Yang TIDAK disentuh: absensi/nilai semester lain, file kode lain, akun, periode aktif.
# Aman dijalankan ulang: kelas yang sudah terisi dilewati.
# =====================================================================
from datetime import date, time, timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from absensi.models import HariLibur, KehadiranSiswa, SesiAbsensi
from akun.models import User
from master.models import Jadwal, Kelas, MataPelajaran, Periode
from nilai.models import Nilai, Penilaian

# kelas -> (tahun ajaran sumber, semester sumber)
SUMBER = {'6A': ('2024/2025', 1), '6B': ('2025/2026', 1)}
MULAI = date(2026, 7, 13)           # awal hari sekolah di semester aktif (bisa diubah)
BATAS_SUDAH_TERISI = 20             # kalau kelas sudah punya >= sekian sesi absen di periode aktif, dilewati

# jadwal tambahan: (kelas, mapel, kata kunci nama guru, hari, jam mulai, jam selesai)
JADWAL_TAMBAHAN = [
    ('6A', 'Muatan Lokal', 'fitriani', Jadwal.Hari.SABTU, time(11, 20), time(12, 30)),
    ('6B', 'Muatan Lokal', 'mita', Jadwal.Hari.SABTU, time(11, 20), time(12, 30)),
    ('6B', 'Koding', 'eka', Jadwal.Hari.JUMAT, time(12, 30), time(13, 40)),
]


class _CobaSaja(Exception):
    """Dipakai untuk membatalkan transaksi pada mode coba."""


class Command(BaseCommand):
    help = 'Isi semester aktif dengan data April (absensi, nilai, jadwal). Tanpa --jalankan hanya mode coba.'

    def add_arguments(self, parser):
        parser.add_argument('--jalankan', action='store_true', help='Simpan sungguhan (tanpa ini = mode coba).')

    def handle(self, *args, **opsi):
        aktif = Periode.objects.filter(aktif=True).first()
        if aktif is None:
            raise CommandError('Tidak ada periode aktif.')
        admin = User.objects.filter(peran='admin').order_by('id').first()
        if admin is None:
            raise CommandError('Akun admin tidak ditemukan.')
        self.stdout.write(self.style.MIGRATE_HEADING(f'Periode aktif: {aktif.tahun_ajaran} Semester {aktif.semester}'))
        try:
            with transaction.atomic():
                self._jadwal(aktif)
                for nama_kelas, (tahun, semester) in SUMBER.items():
                    self._absensi(aktif, nama_kelas, tahun, semester)
                    self._nilai(aktif, nama_kelas, tahun, semester, admin)
                if not opsi['jalankan']:
                    raise _CobaSaja()
        except _CobaSaja:
            self.stdout.write(self.style.WARNING(
                '\nMODE COBA: tidak ada yang disimpan. Kalau sudah sesuai, jalankan lagi dengan --jalankan.'))
            return
        self.stdout.write(self.style.SUCCESS('\nSELESAI: semester aktif terisi.'))

    # ===== FUNGSI BARU: tambah jadwal Mulok & Koding kalau belum ada =====
    def _jadwal(self, aktif):
        self.stdout.write(self.style.MIGRATE_HEADING('\n== Jadwal =='))
        for nama_kelas, nama_mapel, kunci, hari, mulai, selesai in JADWAL_TAMBAHAN:
            kelas = Kelas.objects.get(nama=nama_kelas)
            mapel, _ = MataPelajaran.objects.get_or_create(nama=nama_mapel)
            if Jadwal.objects.filter(periode=aktif, kelas=kelas, mata_pelajaran=mapel).exists():
                self.stdout.write(f'  {nama_kelas} {nama_mapel}: sudah ada di jadwal, dilewati')
                continue
            guru = User.objects.filter(peran='guru', nama_lengkap__icontains=kunci).order_by('id').first()
            if guru is None:
                raise CommandError(f'Guru dengan nama mengandung "{kunci}" tidak ditemukan.')
            Jadwal.objects.create(periode=aktif, guru=guru, kelas=kelas, mata_pelajaran=mapel,
                                  hari=hari, jam_mulai=mulai, jam_selesai=selesai)
            self.stdout.write(f'  {nama_kelas} {nama_mapel}: ditambahkan ({guru.nama_lengkap}, {Jadwal.Hari(hari).label})')

    # ===== FUNGSI BARU: salin hari sekolah semester 1 sumber ke semester aktif =====
    def _absensi(self, aktif, nama_kelas, tahun, semester):
        self.stdout.write(self.style.MIGRATE_HEADING(f'\n== Absensi kelas {nama_kelas} =='))
        kelas = Kelas.objects.get(nama=nama_kelas)
        ada = SesiAbsensi.objects.filter(kelas=kelas, periode=aktif)
        if ada.count() >= BATAS_SUDAH_TERISI:
            self.stdout.write(f'  sudah terisi ({ada.count()} sesi), dilewati')
            return
        sumber = Periode.objects.get(tahun_ajaran=tahun, semester=semester)
        sesi_sumber = list(SesiAbsensi.objects.filter(kelas=kelas, periode=sumber).order_by('tanggal'))
        if not sesi_sumber:
            raise CommandError(f'Absensi sumber {nama_kelas} ({tahun} Sem {semester}) kosong. Jalankan impor_data_april dulu.')
        hari_pakai = {s.tanggal.weekday() for s in sesi_sumber}          # hari apa saja yang dipakai sekolah (0=Senin)

        # hari tujuan: dari MULAI sampai KEMARIN, hari sekolah, bukan libur, belum punya absen
        kemarin = timezone.localdate() - timedelta(days=1)
        sudah = set(ada.values_list('tanggal', flat=True))
        libur = list(HariLibur.objects.filter(tanggal_selesai__gte=MULAI, tanggal_mulai__lte=kemarin))
        tujuan, t = [], MULAI
        while t <= kemarin:
            if t.weekday() in hari_pakai and t not in sudah and not any(l.tanggal_mulai <= t <= l.tanggal_selesai for l in libur):
                tujuan.append(t)
            t += timedelta(days=1)

        pasangan = list(zip(sesi_sumber, tujuan))
        wali = kelas.wali_kelas
        sesi_baru = [SesiAbsensi(kelas=kelas, tanggal=tgl, periode=aktif, status=SesiAbsensi.Status.SELESAI, diisi_oleh=wali)
                     for _, tgl in pasangan]
        SesiAbsensi.objects.bulk_create(sesi_baru)
        per_tanggal = {s.tanggal: s for s in SesiAbsensi.objects.filter(kelas=kelas, periode=aktif,
                                                                         tanggal__in=[tgl for _, tgl in pasangan])}
        baris = []
        for asal, tgl in pasangan:
            for k in KehadiranSiswa.objects.filter(sesi=asal):
                baris.append(KehadiranSiswa(sesi=per_tanggal[tgl], siswa_id=k.siswa_id, status=k.status))
        KehadiranSiswa.objects.bulk_create(baris, batch_size=2000)
        jumlah_h = sum(1 for b in baris if b.status == 'H')
        persen = round(100 * jumlah_h / len(baris), 1) if baris else 0
        self.stdout.write(f'  hari sumber: {len(sesi_sumber)}, hari tujuan: {len(tujuan)}, disalin: {len(pasangan)} hari '
                          f'({pasangan[0][1]:%d/%m/%Y} - {pasangan[-1][1]:%d/%m/%Y}), {len(baris)} baris kehadiran, hadir {persen}%')
        if len(sesi_sumber) > len(tujuan):
            self.stdout.write(f'  catatan: {len(sesi_sumber) - len(tujuan)} hari sumber tidak terpakai (hari tujuan lebih sedikit)')

    # ===== FUNGSI BARU: salin nilai ST/ASTS/ASAS semester 1 sumber ke semester aktif =====
    def _nilai(self, aktif, nama_kelas, tahun, semester, admin):
        self.stdout.write(self.style.MIGRATE_HEADING(f'\n== Nilai kelas {nama_kelas} =='))
        kelas = Kelas.objects.get(nama=nama_kelas)
        sumber = Periode.objects.get(tahun_ajaran=tahun, semester=semester)
        kolom_sumber = (Penilaian.objects.filter(periode=sumber, kelas=kelas)
                        .exclude(jenis=Penilaian.Jenis.HARIAN).select_related('mata_pelajaran'))
        if not kolom_sumber.exists():
            raise CommandError(f'Nilai sumber {nama_kelas} ({tahun} Sem {semester}) kosong. Jalankan impor_nilai_april dulu.')
        tanggal_jenis = {Penilaian.Jenis.ST: date(2026, 9, 14), Penilaian.Jenis.ASTS: date(2026, 10, 12),
                         Penilaian.Jenis.ASAS: date(2026, 11, 16)}
        per_mapel = {}
        for kolom in kolom_sumber:
            per_mapel.setdefault(kolom.mata_pelajaran, []).append(kolom)
        total = 0
        for mapel, daftar in sorted(per_mapel.items(), key=lambda x: x[0].nama):
            if Penilaian.objects.filter(periode=aktif, kelas=kelas, mata_pelajaran=mapel).exclude(
                    jenis=Penilaian.Jenis.HARIAN).exists():
                self.stdout.write(f'  {mapel.nama}: sudah ada nilai di semester aktif, dilewati')
                continue
            jadwal = Jadwal.objects.filter(periode=aktif, kelas=kelas, mata_pelajaran=mapel).select_related('guru').first()
            pemilik = jadwal.guru if jadwal else admin
            n = 0
            for kolom in daftar:
                baru = Penilaian.objects.create(
                    periode=aktif, kelas=kelas, mata_pelajaran=mapel, jenis=kolom.jenis, bab=kolom.bab,
                    catatan=kolom.catatan, tanggal=tanggal_jenis[kolom.jenis] + timedelta(days=7 * ((kolom.bab or 1) - 1)),
                    dibuat_oleh=pemilik)
                isi = [Nilai(penilaian=baru, siswa_id=v.siswa_id, angka=v.angka)
                       for v in Nilai.objects.filter(penilaian=kolom)]
                Nilai.objects.bulk_create(isi, batch_size=2000)
                n += len(isi)
            total += n
            self.stdout.write(f'  {mapel.nama}: {len(daftar)} kolom, {n} nilai (pemilik kolom: {pemilik.nama_lengkap})'
                              + ('' if jadwal else '  [PERHATIAN: mapel ini belum ada di jadwal]'))
        self.stdout.write(f'  total {total} nilai')
