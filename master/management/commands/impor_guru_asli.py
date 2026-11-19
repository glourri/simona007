# =====================================================================
# 🆕 impor_guru_asli.py - MASUKKAN guru asli SDN 007 (dari export Dapodik) ke SIMONA
#
# Cara pakai (CMD, di folder simona007, Laragon nyala, venv aktif):
#   1) COBA DULU (tidak menyimpan apa pun):   python manage.py impor_guru_asli
#   2) Simpan sungguhan:                      python manage.py impor_guru_asli --jalankan
#
# Yang dibaca dari file Dapodik: HANYA Nama dan NIP. Data pribadi lain (HP, email, NIK,
# alamat, rekening, dll) tidak dibaca dan tidak disimpan.
# Akun dibuat: peran guru, username = nama depan (huruf kecil), password awal = NIP
# (kalau NIP kosong = username), wajib ganti password saat login pertama.
# Tidak disentuh: akun admin, akun guru lama, wali kelas, jadwal.
# Aman dijalankan ulang: guru dengan nama sama dilewati.
# File dicari di  ..\data_april\daftar-guru*.xlsx  (atau pakai --file "lokasi file").
# JANGAN commit file Dapodik ke GitHub.
# =====================================================================
import re
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from openpyxl import load_workbook

from akun.models import User


class _CobaSaja(Exception):
    pass


def _angka_jadi_teks(nilai):
    """NIP kadang terbaca sebagai angka oleh Excel -> jadikan teks tanpa '.0'."""
    if nilai is None:
        return ''
    if isinstance(nilai, float) and nilai.is_integer():
        nilai = int(nilai)
    return str(nilai).strip()


class Command(BaseCommand):
    help = 'Masukkan akun guru asli dari export Dapodik (hanya nama & NIP). Tanpa --jalankan = mode coba.'

    def add_arguments(self, parser):
        parser.add_argument('--jalankan', action='store_true')
        parser.add_argument('--file', default='')

    def handle(self, *args, **opsi):
        if opsi['file']:
            path = Path(opsi['file'])
        else:
            cocok = sorted((Path(settings.BASE_DIR).parent / 'data_april').glob('daftar-guru*.xlsx'))
            if not cocok:
                raise CommandError('File daftar-guru*.xlsx tidak ada di folder data_april.')
            path = cocok[0]
        if not path.exists():
            raise CommandError(f'File tidak ditemukan: {path}')

        ws = load_workbook(path, data_only=True).worksheets[0]
        baris = list(ws.iter_rows(values_only=True))
        # cari baris judul (yang berisi "Nama" dan "NIP") supaya tahan kalau posisinya bergeser
        idx = next((i for i, r in enumerate(baris) if r and 'Nama' in r and 'NIP' in r), None)
        if idx is None:
            raise CommandError('Kolom "Nama" dan "NIP" tidak ditemukan di file.')
        kolom_nama, kolom_nip = baris[idx].index('Nama'), baris[idx].index('NIP')

        try:
            with transaction.atomic():
                for r in baris[idx + 1:]:
                    if r[kolom_nama]:
                        self._buat(str(r[kolom_nama]).strip(), _angka_jadi_teks(r[kolom_nip]))
                if not opsi['jalankan']:
                    raise _CobaSaja()
        except _CobaSaja:
            self.stdout.write(self.style.WARNING('\nMODE COBA: tidak ada yang disimpan. Tambahkan --jalankan.'))
            return
        self.stdout.write(self.style.SUCCESS('\nSELESAI: akun guru tersimpan.'))

    def _buat(self, nama, nip):
        if User.objects.filter(nama_lengkap__iexact=nama, peran='guru').exists():
            self.stdout.write(f'  dilewati (sudah ada): {nama}')
            return
        depan = re.sub(r'[^a-z0-9]', '', nama.split(',')[0].split()[0].lower()) or 'guru'
        username, n = depan, 1
        while User.objects.filter(username__iexact=username).exists():
            n += 1
            username = f'{depan}{n}'
        akun = User(username=username, nama_lengkap=nama, nip=nip, peran='guru', wajib_ganti_password=True)
        akun.set_password(akun.password_awal())
        akun.save()
        self.stdout.write(f'  DIBUAT: {username:12} {nama}  (password awal: {"NIP" if nip else "username"})')
