import datetime
import json

from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from master.models import Periode
from .models import HariLibur, KehadiranSiswa, SesiAbsensi


# ===== FUNGSI LAMA (tidak berubah): ubah teks "2026-11-04" jadi tanggal; kosong/salah -> cadangan =====
def baca_tanggal(teks, cadangan):
    try:
        return datetime.date.fromisoformat(teks)
    except (TypeError, ValueError):
        return cadangan


# ===== FUNGSI BARU: pemeriksaan tanggal, dipindah ke sini supaya bisa dipakai 2 view =====
# Hasil: teks alasan kalau tanggal TIDAK boleh diabsen, atau '' kalau boleh
def cek_blokir(kelas, periode, tanggal, hari_ini):
    if kelas is None:
        return 'Anda belum terdaftar sebagai wali kelas. Silakan hubungi admin.'
    if periode is None:
        return 'Belum ada periode (tahun ajaran) yang aktif. Silakan hubungi admin.'
    if tanggal > hari_ini:
        return 'Absensi belum bisa diisi untuk tanggal yang belum tiba.'
    if tanggal.weekday() == 6:   # 0 = Senin ... 6 = Minggu
        return 'Hari Minggu, sekolah libur.'
    libur = HariLibur.cari(tanggal)
    if libur:
        return f'Hari libur: {libur.keterangan}.'
    return ''


# ===== FUNGSI DIUBAH: halaman Isi Absensi (pemeriksaan tanggal sekarang memakai cek_blokir) =====
@login_required
def isi_absensi(request):
    if request.user.peran != 'guru':
        return redirect('dashboard_admin')

    hari_ini = timezone.localdate()
    periode = Periode.objects.filter(aktif=True).first()

    # 1) Kelas perwalian guru ini
    daftar_kelas = request.user.kelas_perwalian.all()
    kelas = None
    kelas_dipilih = request.GET.get('kelas')
    if kelas_dipilih:
        kelas = daftar_kelas.filter(pk=kelas_dipilih).first()
    if kelas is None:
        kelas = daftar_kelas.first()

    # 2) Tanggal dari alamat, kalau tidak ada -> hari ini
    tanggal = baca_tanggal(request.GET.get('tanggal'), hari_ini)

    # 3) Boleh diabsen atau tidak
    pesan_blokir = cek_blokir(kelas, periode, tanggal, hari_ini)

    jumlah_siswa = kelas.siswa.filter(aktif=True).count() if kelas else 0
    langkah = 2 if request.GET.get('langkah') == '2' and not pesan_blokir else 1

    # 4) Sesi yang sudah ada + daftar siswa (langkah 2)
    sesi = None
    baris = []
    if not pesan_blokir:
        sesi = SesiAbsensi.objects.filter(kelas=kelas, tanggal=tanggal).first()
    if langkah == 2:
        status_tersimpan = {}
        if sesi:
            status_tersimpan = dict(sesi.kehadiran.values_list('siswa_id', 'status'))
        for siswa in kelas.siswa.filter(aktif=True).order_by('nama_lengkap'):
            baris.append({'siswa': siswa, 'status': status_tersimpan.get(siswa.id, '')})

    konteks = {
        'periode': periode,
        'daftar_kelas': daftar_kelas,
        'kelas': kelas,
        'tanggal': tanggal,
        'hari_ini': hari_ini,
        'pesan_blokir': pesan_blokir,
        'jumlah_siswa': jumlah_siswa,
        'langkah': langkah,
        'sesi': sesi,
        'baris': baris,
        'jumlah_terisi': sum(1 for b in baris if b['status']),
        'pilihan_status': KehadiranSiswa.Status.choices,
    }
    return render(request, 'absensi/isi_absensi.html', konteks)


# ===== FUNGSI BARU: menerima "surat" dari JavaScript dan menyimpannya sebagai draft =====
# Isi surat (JSON): {"kelas": 1, "tanggal": "2026-11-04", "perubahan": [{"siswa": 5, "status": "S"}, ...]}
@login_required
@require_POST                       # hanya menerima kiriman (POST), bukan dibuka lewat alamat biasa
def simpan_draft(request):
    # Penjaga 1: hanya guru
    if request.user.peran != 'guru':
        return JsonResponse({'ok': False, 'pesan': 'Hanya guru yang bisa mengisi absensi.'}, status=403)

    # Penjaga 2: suratnya harus bisa dibaca
    try:
        data = json.loads(request.body)
    except ValueError:
        return JsonResponse({'ok': False, 'pesan': 'Data tidak terbaca. Muat ulang halaman.'}, status=400)

    # Penjaga 3: kelasnya harus kelas perwalian guru ini (guru lain tidak bisa mengisi)
    kelas = request.user.kelas_perwalian.filter(pk=data.get('kelas')).first()
    if kelas is None:
        return JsonResponse({'ok': False, 'pesan': 'Anda bukan wali kelas ini.'}, status=403)

    # Penjaga 4: tanggalnya harus sah dan tidak diblokir (sama seperti di halaman)
    tanggal = baca_tanggal(data.get('tanggal'), None)
    if tanggal is None:
        return JsonResponse({'ok': False, 'pesan': 'Tanggal tidak valid.'}, status=400)
    periode = Periode.objects.filter(aktif=True).first()
    pesan_blokir = cek_blokir(kelas, periode, tanggal, timezone.localdate())
    if pesan_blokir:
        return JsonResponse({'ok': False, 'pesan': pesan_blokir}, status=400)

    # Penjaga 5: saring perubahan -> siswa harus aktif di kelas ini, status harus H/S/I/A
    status_sah = set(KehadiranSiswa.Status.values)
    siswa_kelas = set(kelas.siswa.filter(aktif=True).values_list('pk', flat=True))
    bersih = []
    for item in data.get('perubahan') or []:
        try:
            siswa_id = int(item.get('siswa'))
        except (TypeError, ValueError, AttributeError):
            continue
        status = item.get('status')
        if siswa_id in siswa_kelas and status in status_sah:
            bersih.append((siswa_id, status))
    if not bersih:
        return JsonResponse({'ok': False, 'pesan': 'Tidak ada data yang bisa disimpan.'}, status=400)

    # Simpan. transaction.atomic = "semua tersimpan, atau tidak sama sekali"
    try:
        with transaction.atomic():
            sesi, dibuat = SesiAbsensi.objects.get_or_create(
                kelas=kelas, tanggal=tanggal,
                defaults={'periode': periode, 'diisi_oleh': request.user},
            )
            for siswa_id, status in bersih:
                KehadiranSiswa.objects.update_or_create(
                    sesi=sesi, siswa_id=siswa_id, defaults={'status': status},
                )
            sesi.diisi_oleh = request.user
            sesi.save()   # memperbarui diubah_pada otomatis
    except IntegrityError:
        # Jarang terjadi: dua kiriman datang bersamaan. Minta JavaScript kirim ulang.
        return JsonResponse({'ok': False, 'pesan': 'Sedang sibuk, coba klik lagi.'}, status=409)

    return JsonResponse({
        'ok': True,
        'status': sesi.get_status_display(),
        'diubah': timezone.localtime(sesi.diubah_pada).strftime('%H.%M'),
        'terisi': sesi.kehadiran.exclude(status='').count(),
    })