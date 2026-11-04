import datetime
import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from master.models import Periode
from .models import HariLibur, KehadiranSiswa, SesiAbsensi


# ===== FUNGSI LAMA: ubah teks "2026-11-04" jadi tanggal; kosong/salah -> cadangan =====
def baca_tanggal(teks, cadangan):
    try:
        return datetime.date.fromisoformat(teks)
    except (TypeError, ValueError):
        return cadangan


# ===== FUNGSI LAMA: teks alasan kalau tanggal TIDAK boleh diabsen, atau '' kalau boleh =====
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


# ===== FUNGSI BARU: alamat halaman Isi Absensi untuk kelas & tanggal tertentu =====
def alamat_absensi(kelas, tanggal, langkah=None):
    alamat = f"{reverse('isi_absensi')}?kelas={kelas.pk}&tanggal={tanggal.isoformat()}"
    if langkah:
        alamat += f'&langkah={langkah}'
    return alamat


# ===== FUNGSI DIUBAH: halaman Isi Absensi, sekarang 4 layar (1, 2, 3, selesai) =====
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

    # 2) Tanggal & pemeriksaan blokir
    tanggal = baca_tanggal(request.GET.get('tanggal'), hari_ini)
    pesan_blokir = cek_blokir(kelas, periode, tanggal, hari_ini)
    jumlah_siswa = kelas.siswa.filter(aktif=True).count() if kelas else 0

    # 3) DIUBAH: tentukan layar. 1 = pilih, 2 = isi, 3 = konfirmasi, 4 = selesai
    langkah = 1
    diminta = request.GET.get('langkah')
    if not pesan_blokir:
        if diminta in ('2', '3'):
            langkah = int(diminta)
        elif diminta == 'selesai':
            langkah = 4

    # 4) Sesi + daftar siswa
    sesi = None
    baris = []
    if not pesan_blokir:
        sesi = SesiAbsensi.objects.filter(kelas=kelas, tanggal=tanggal).first()
    if langkah in (2, 3):
        status_tersimpan = {}
        if sesi:
            status_tersimpan = dict(sesi.kehadiran.values_list('siswa_id', 'status'))
        for siswa in kelas.siswa.filter(aktif=True).order_by('nama_lengkap'):
            baris.append({'siswa': siswa, 'status': status_tersimpan.get(siswa.id, '')})

    # 5) BARU: penjaga langkah 3 -> semua siswa wajib terisi. Kalau belum, balik ke langkah 2
    siswa_belum = [b['siswa'].nama_lengkap for b in baris if not b['status']]
    tampilkan_peringatan = False
    if langkah == 3 and (sesi is None or siswa_belum):
        langkah = 2
        tampilkan_peringatan = True

    # 6) BARU: layar selesai hanya kalau sesinya memang sudah "Selesai"
    if langkah == 4 and (sesi is None or sesi.status != SesiAbsensi.Status.SELESAI):
        langkah = 1

    # 7) BARU: jumlah per status untuk 4 kartu ringkasan
    ringkasan = [
        {'kode': kode, 'label': label, 'jumlah': sum(1 for b in baris if b['status'] == kode)}
        for kode, label in KehadiranSiswa.Status.choices
    ]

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
        'siswa_belum': siswa_belum,                     # BARU
        'tampilkan_peringatan': tampilkan_peringatan,   # BARU
        'ringkasan': ringkasan,                         # BARU
    }
    return render(request, 'absensi/isi_absensi.html', konteks)


# ===== FUNGSI LAMA: menerima "surat" JavaScript dan menyimpannya sebagai draft =====
@login_required
@require_POST
def simpan_draft(request):
    if request.user.peran != 'guru':
        return JsonResponse({'ok': False, 'pesan': 'Hanya guru yang bisa mengisi absensi.'}, status=403)

    try:
        data = json.loads(request.body)
    except ValueError:
        return JsonResponse({'ok': False, 'pesan': 'Data tidak terbaca. Muat ulang halaman.'}, status=400)

    kelas = request.user.kelas_perwalian.filter(pk=data.get('kelas')).first()
    if kelas is None:
        return JsonResponse({'ok': False, 'pesan': 'Anda bukan wali kelas ini.'}, status=403)

    tanggal = baca_tanggal(data.get('tanggal'), None)
    if tanggal is None:
        return JsonResponse({'ok': False, 'pesan': 'Tanggal tidak valid.'}, status=400)
    periode = Periode.objects.filter(aktif=True).first()
    pesan_blokir = cek_blokir(kelas, periode, tanggal, timezone.localdate())
    if pesan_blokir:
        return JsonResponse({'ok': False, 'pesan': pesan_blokir}, status=400)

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
            sesi.save()
    except IntegrityError:
        return JsonResponse({'ok': False, 'pesan': 'Sedang sibuk, coba klik lagi.'}, status=409)

    return JsonResponse({
        'ok': True,
        'status': sesi.get_status_display(),
        'diubah': timezone.localtime(sesi.diubah_pada).strftime('%H.%M'),
        'terisi': sesi.kehadiran.exclude(status='').count(),
    })


# ===== FUNGSI BARU: tombol "Simpan Permanen" -> cek lengkap, lalu ubah status jadi Selesai =====
@login_required
@require_POST
def simpan_permanen(request):
    if request.user.peran != 'guru':
        return redirect('dashboard_admin')

    kelas = request.user.kelas_perwalian.filter(pk=request.POST.get('kelas')).first()
    tanggal = baca_tanggal(request.POST.get('tanggal'), None)
    if kelas is None or tanggal is None:
        messages.error(request, 'Data absensi tidak valid. Silakan ulangi dari awal.')
        return redirect('isi_absensi')

    periode = Periode.objects.filter(aktif=True).first()
    pesan_blokir = cek_blokir(kelas, periode, tanggal, timezone.localdate())
    if pesan_blokir:
        messages.error(request, pesan_blokir)
        return redirect(alamat_absensi(kelas, tanggal))

    # Cek ulang di server: semua siswa aktif harus sudah punya status
    sesi = SesiAbsensi.objects.filter(kelas=kelas, tanggal=tanggal).first()
    terisi = set()
    if sesi:
        terisi = set(sesi.kehadiran.exclude(status='').values_list('siswa_id', flat=True))
    ada_yang_belum = kelas.siswa.filter(aktif=True).exclude(pk__in=terisi).exists()
    if sesi is None or ada_yang_belum:
        # Balik ke langkah 3 -> otomatis dilempar ke langkah 2 + peringatan nama siswa
        return redirect(alamat_absensi(kelas, tanggal, 3))

    # Beri "stempel" Selesai
    sesi.status = SesiAbsensi.Status.SELESAI
    sesi.diisi_oleh = request.user
    sesi.save()
    messages.success(request, 'Absensi berhasil disimpan permanen.')   # muncul sebagai pop-up (toast)
    return redirect(alamat_absensi(kelas, tanggal, 'selesai'))