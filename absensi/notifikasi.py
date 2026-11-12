# =====================================================================
# 🆕 BARU (Kajol) - Isi lonceng notifikasi untuk ADMIN dan GURU
# ✏️ DIUBAH (Revisi): kalimat notifikasi dipersingkat
#
# Notifikasi TIDAK disimpan di database. Setiap kali halaman dibuka,
# isinya dihitung ulang dari data absensi yang sudah ada:
#   - tidak perlu tabel baru / migrate
#   - tidak ada yang perlu "mengirim" notifikasi
#   - begitu masalahnya beres (mis. absen disimpan), notifnya hilang sendiri
#
# Setiap notifikasi berupa dict:
#   kunci : tanda unik (dipakai browser untuk mengingat "sudah dibaca")
#   ikon  : nama ikon Bootstrap Icons
#   warna : hijau / kuning / merah / biru  (warna lingkaran ikon)
#   judul, teks, waktu : tulisan yang tampil
#   url   : halaman tujuan saat diklik ('' = tidak bisa diklik)
#
# Ada 2 sumber notifikasi:
#   - ABSENSI (data Kajol)
#   - NILAI   (data Lulu) -> memakai fungsi Lulu yang SAMA dengan kartu
#             "Progres nilai" di dashboard guru: ambil_tugas_guru() & susun_rekap()
# =====================================================================
import logging
from datetime import timedelta

from django.db.models import Count
from django.urls import reverse
from django.utils import timezone

from master.models import Kelas, Periode

from .models import HariLibur, KehadiranSiswa, SesiAbsensi
from .views import alamat_absensi
from .views_admin import tanggal_indo

JAM_PENGINGAT_ADMIN = 10   # admin baru diingatkan "kelas belum absen" mulai jam 10.00
BATAS_ALPA = 3             # siswa dianggap "sering alpa" kalau alpa >= 3 kali dalam bulan ini
BATAS_HARI_DRAFT = 14      # draft yang lebih lama dari 14 hari tidak diingatkan lagi
MAKS_DAFTAR = 3            # nama mapel/kelas yang ditulis di satu notif, sisanya "dan N lainnya"

catatan = logging.getLogger(__name__)


def alasan_libur(tanggal):
    """'' kalau hari sekolah. Kalau libur: alasannya. Aturannya sama dengan cek_blokir()."""
    if tanggal.weekday() == 6:   # 6 = Minggu
        return 'Hari Minggu'
    libur = HariLibur.cari(tanggal)
    return libur.keterangan if libur else ''


def notif(kunci, ikon, warna, judul, teks, url='', waktu=''):
    return {'kunci': kunci, 'ikon': ikon, 'warna': warna, 'judul': judul,
            'teks': teks, 'url': url, 'waktu': waktu}


def siswa_sering_alpa(hari_ini, daftar_kelas=None):
    """Siswa dengan alpa >= BATAS_ALPA bulan ini (hanya dari absen yang Selesai)."""
    data = KehadiranSiswa.objects.filter(
        status='A',
        sesi__status=SesiAbsensi.Status.SELESAI,
        sesi__tanggal__range=(hari_ini.replace(day=1), hari_ini),
    )
    if daftar_kelas is not None:
        data = data.filter(sesi__kelas__in=daftar_kelas)
    return (
        data.values('siswa_id', 'siswa__nama_lengkap', 'sesi__kelas_id', 'sesi__kelas__nama')
        .annotate(jumlah=Count('id'))
        .filter(jumlah__gte=BATAS_ALPA)
        .order_by('-jumlah', 'siswa__nama_lengkap')
    )


def ringkas(daftar_teks):
    """['A', 'B', 'C', 'D', 'E'] -> 'A, B, C dan 2 lainnya'"""
    if len(daftar_teks) <= MAKS_DAFTAR:
        return ', '.join(daftar_teks)
    return ', '.join(daftar_teks[:MAKS_DAFTAR]) + f' dan {len(daftar_teks) - MAKS_DAFTAR} lainnya'


# ---------------------------------------------------------------------
# BAGIAN NILAI (data Lulu)
# ---------------------------------------------------------------------
def cek_nilai_guru(guru, periode):
    """
    Untuk setiap kelas + mapel yang diajar guru, kelompokkan menjadi:
      kosong : belum ada penilaian sumatif sama sekali
      kurang : sudah ada penilaian, tapi ada siswa yang nilainya belum lengkap
    Hitungannya memakai fungsi Lulu, jadi angkanya sama dengan dashboard guru.
    """
    # Di-import di dalam fungsi: kalau app nilai sedang diubah Lulu,
    # error-nya tidak membuat seluruh website ikut mati saat dinyalakan.
    from nilai.views import ambil_tugas_guru, susun_rekap

    kosong, kurang = [], []
    for kelas, mapel in ambil_tugas_guru(guru, periode):
        rekap = susun_rekap(kelas, mapel, periode)
        jumlah_siswa = rekap['jumlah_siswa']
        if not jumlah_siswa:
            continue
        nama = f'{getattr(mapel, "nama", mapel)} {kelas.nama}'
        if not rekap['kolom_st']:
            kosong.append(nama)
        elif rekap['jumlah_lengkap'] < jumlah_siswa:
            kurang.append({'nama': nama, 'belum': jumlah_siswa - rekap['jumlah_lengkap'], 'total': jumlah_siswa})
    return kosong, kurang


def notifikasi_nilai_guru(user, periode):
    daftar = []
    kosong, kurang = cek_nilai_guru(user, periode)
    if kurang:
        if len(kurang) == 1:
            teks = f'{kurang[0]["belum"]} dari {kurang[0]["total"]} siswa belum lengkap nilainya.'
        else:
            teks = 'Mapel: ' + ringkas([k['nama'] for k in kurang]) + '.'
        judul = (f'Nilai {kurang[0]["nama"]} belum lengkap' if len(kurang) == 1
                 else f'Nilai {len(kurang)} mapel belum lengkap')
        daftar.append(notif(
            'nilai-kurang-' + '-'.join(f'{k["nama"]}:{k["belum"]}' for k in kurang),
            'journal-text', 'kuning', judul, teks, reverse('input_nilai'),
        ))
    if kosong:
        daftar.append(notif(
            'nilai-kosong-' + '-'.join(kosong), 'journal-plus', 'biru',
            f'{len(kosong)} mapel belum ada nilai sama sekali',
            ringkas(kosong) + '.',                                    # ✏️ DIUBAH (Revisi)
            reverse('input_nilai'),
        ))
    return daftar


def notifikasi_nilai_admin(periode):
    """Satu notif per guru yang nilainya belum lengkap."""
    from django.contrib.auth import get_user_model

    daftar = []
    for guru in get_user_model().objects.filter(peran='guru', is_active=True).order_by('nama_lengkap'):
        kosong, kurang = cek_nilai_guru(guru, periode)
        belum = kosong + [k['nama'] for k in kurang]
        if belum:
            daftar.append(notif(
                f'nilai-guru-{guru.pk}-' + '-'.join(belum), 'journal-x', 'kuning',
                f'{guru.nama_lengkap or guru.username}: nilai {len(belum)} mapel belum lengkap',
                ringkas(belum) + '.',
                reverse('monitoring_nilai'),
            ))
    return daftar


def aman(fungsi, *args):
    """
    Jalankan bagian NILAI dengan aman: kalau kode nilai sedang error/berubah,
    lonceng tetap tampil (hanya tanpa notif nilai) dan halaman tidak ikut error.
    Detail error tetap dicatat di CMD supaya bisa diperbaiki.
    """
    try:
        return fungsi(*args)
    except Exception:
        catatan.exception('Notifikasi nilai gagal dihitung')
        return []


# ---------------------------------------------------------------------
# NOTIFIKASI ADMIN
# ---------------------------------------------------------------------
def notifikasi_admin(hari_ini, sekarang):
    daftar = []
    sesi_hari_ini = SesiAbsensi.objects.filter(tanggal=hari_ini).select_related('kelas')

    # 1) Kelas belum absen (hari sekolah saja, mulai jam 10.00)
    if not alasan_libur(hari_ini) and sekarang.hour >= JAM_PENGINGAT_ADMIN:
        sudah = set(sesi_hari_ini.values_list('kelas_id', flat=True))
        belum = [k.nama for k in Kelas.objects.filter(siswa__aktif=True).distinct().order_by('nama')
                 if k.id not in sudah]
        if belum:
            daftar.append(notif(
                f'belum-{hari_ini}-{"-".join(belum)}', 'alarm', 'kuning',
                f'{len(belum)} kelas belum absen hari ini',
                'Kelas ' + ', '.join(belum),
                reverse('dashboard_admin'),
            ))

    # 2) Absen yang masih Draft (sudah dimulai tapi belum disimpan permanen)
    drafts = (SesiAbsensi.objects.filter(status=SesiAbsensi.Status.DRAFT,
                                         tanggal__range=(hari_ini - timedelta(days=BATAS_HARI_DRAFT), hari_ini))
              .select_related('kelas').order_by('-tanggal'))
    for s in drafts:
        daftar.append(notif(
            f'draft-{s.pk}', 'pencil-square', 'kuning',
            f'Kelas {s.kelas.nama} masih Draft',
            f'Absen {tanggal_indo(s.tanggal)} belum disimpan permanen.',
            reverse('detail_absensi', args=[s.pk]),
        ))

    # 3) Siswa sering alpa bulan ini
    for a in siswa_sering_alpa(hari_ini):
        daftar.append(notif(
            f'alpa-{a["siswa_id"]}-{hari_ini:%Y%m}-{a["jumlah"]}', 'exclamation-triangle', 'merah',
            f'{a["siswa__nama_lengkap"]} sering alpa',
            f'Kelas {a["sesi__kelas__nama"]} · {a["jumlah"]} kali alpa bulan ini.',
            f'{reverse("monitoring_kehadiran")}?kelas={a["sesi__kelas_id"]}',
        ))

    # 4) NILAI: guru yang nilainya belum lengkap (semester aktif)
    periode = Periode.objects.filter(aktif=True).first()
    if periode:
        daftar += aman(notifikasi_nilai_admin, periode)

    # 5) Kelas yang sudah selesai absen hari ini (terbaru di atas)
    for s in sesi_hari_ini.filter(status=SesiAbsensi.Status.SELESAI).order_by('-diubah_pada'):
        daftar.append(notif(
            f'selesai-{s.pk}', 'check-circle', 'hijau',
            f'Kelas {s.kelas.nama} selesai absen',
            'Absensi hari ini tersimpan.',                            # ✏️ DIUBAH (Revisi)
            reverse('detail_absensi', args=[s.pk]),
            timezone.localtime(s.diubah_pada).strftime('%H.%M'),
        ))
    return daftar


# ---------------------------------------------------------------------
# NOTIFIKASI GURU (wali kelas)
# ---------------------------------------------------------------------
def notifikasi_guru(user, hari_ini):
    daftar = []
    kelas_saya = list(user.kelas_perwalian.all())
    libur_hari_ini = alasan_libur(hari_ini)

    for kelas in kelas_saya:
        # 1) Absen hari ini: belum diisi / masih Draft
        sesi = SesiAbsensi.objects.filter(kelas=kelas, tanggal=hari_ini).first()
        if not libur_hari_ini:
            if sesi is None:
                daftar.append(notif(
                    f'belum-{kelas.pk}-{hari_ini}', 'alarm', 'kuning',
                    f'Absen Kelas {kelas.nama} hari ini belum diisi',
                    'Klik untuk mengisi.',                            # ✏️ DIUBAH (Revisi)
                    alamat_absensi(kelas, hari_ini),
                ))
            elif sesi.status == SesiAbsensi.Status.DRAFT:
                daftar.append(notif(
                    f'draft-{sesi.pk}', 'pencil-square', 'kuning',
                    f'Absen Kelas {kelas.nama} hari ini masih Draft',
                    'Belum disimpan permanen.',                       # ✏️ DIUBAH (Revisi)
                    alamat_absensi(kelas, hari_ini, 2),
                ))

        # 2) Draft terlupa di hari-hari sebelumnya
        lama = (SesiAbsensi.objects.filter(kelas=kelas, status=SesiAbsensi.Status.DRAFT,
                                           tanggal__range=(hari_ini - timedelta(days=BATAS_HARI_DRAFT),
                                                           hari_ini - timedelta(days=1)))
                .order_by('-tanggal'))
        for s in lama:
            daftar.append(notif(
                f'draft-{s.pk}', 'clock-history', 'merah',
                f'Absen {tanggal_indo(s.tanggal)} belum selesai',
                f'Kelas {kelas.nama} masih Draft.',                   # ✏️ DIUBAH (Revisi)
                alamat_absensi(kelas, s.tanggal, 2),
            ))

    # 3) Siswa di kelasnya yang sering alpa bulan ini
    if kelas_saya:
        for a in siswa_sering_alpa(hari_ini, kelas_saya):
            daftar.append(notif(
                f'alpa-{a["siswa_id"]}-{hari_ini:%Y%m}-{a["jumlah"]}', 'exclamation-triangle', 'merah',
                f'{a["siswa__nama_lengkap"]} sering alpa',
                f'{a["jumlah"]} kali alpa bulan ini.',                # ✏️ DIUBAH (Revisi)
                f'{reverse("rekap_absensi")}?kelas={a["sesi__kelas_id"]}',
            ))

    # 4) NILAI: mapel yang diajar guru ini dan nilainya belum lengkap
    periode = Periode.objects.filter(aktif=True).first()
    if periode:
        daftar += aman(notifikasi_nilai_guru, user, periode)

    # 5) Besok mulai libur (dari data Hari Libur yang diisi admin)
    besok = hari_ini + timedelta(days=1)
    libur_besok = HariLibur.cari(besok)
    if libur_besok and not HariLibur.cari(hari_ini):
        daftar.append(notif(
            f'libur-{libur_besok.pk}', 'calendar-heart', 'biru',
            f'Besok libur: {libur_besok.keterangan}',
            f'Sampai {tanggal_indo(libur_besok.tanggal_selesai)}.',   # ✏️ DIUBAH (Revisi)
        ))
    return daftar


# ---------------------------------------------------------------------
# PINTU MASUK: dipanggil oleh tag {% lonceng %} di base_admin & base_guru
# ---------------------------------------------------------------------
def notifikasi_untuk(user):
    if not user.is_authenticated:
        return []
    hari_ini = timezone.localdate()
    if user.peran == 'admin':
        return notifikasi_admin(hari_ini, timezone.localtime())
    if user.peran == 'guru':
        return notifikasi_guru(user, hari_ini)
    return []