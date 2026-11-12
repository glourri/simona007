import calendar
import datetime
import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from master.models import Periode
from .models import HariLibur, KehadiranSiswa, SesiAbsensi


# BARU: nama bulan dalam bahasa Indonesia (indeks 0 = Januari)
BULAN = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
         'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember']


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


# ===== FUNGSI LAMA: alamat halaman Isi Absensi untuk kelas & tanggal tertentu =====
def alamat_absensi(kelas, tanggal, langkah=None):
    alamat = f"{reverse('isi_absensi')}?kelas={kelas.pk}&tanggal={tanggal.isoformat()}"
    if langkah:
        alamat += f'&langkah={langkah}'
    return alamat


# ===== FUNGSI BARU: ambil kelas perwalian guru (dipakai Isi Absensi & Rekap) =====
def pilih_kelas(request):
    daftar_kelas = request.user.kelas_perwalian.all()
    kelas = None
    kelas_dipilih = request.GET.get('kelas')
    if kelas_dipilih:
        kelas = daftar_kelas.filter(pk=kelas_dipilih).first()
    if kelas is None:
        kelas = daftar_kelas.first()
    return daftar_kelas, kelas


# ===== FUNGSI DIUBAH: halaman Isi Absensi (pemilihan kelas sekarang memakai pilih_kelas) =====
@login_required
def isi_absensi(request):
    if request.user.peran != 'guru':
        return redirect('dashboard_admin')

    hari_ini = timezone.localdate()
    periode = Periode.objects.filter(aktif=True).first()
    daftar_kelas, kelas = pilih_kelas(request)

    tanggal = baca_tanggal(request.GET.get('tanggal'), hari_ini)
    pesan_blokir = cek_blokir(kelas, periode, tanggal, hari_ini)
    jumlah_siswa = kelas.siswa.filter(aktif=True).count() if kelas else 0

    # Layar: 1 = pilih, 2 = isi, 3 = konfirmasi
    # ✏️ DIUBAH (Revisi): layar ke-4 "Absensi berhasil disimpan" dihapus.
    # Setelah Simpan Permanen guru langsung kembali ke Dashboard (lihat simpan_permanen).
    langkah = 1
    diminta = request.GET.get('langkah')
    if not pesan_blokir and diminta in ('2', '3'):
        langkah = int(diminta)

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

    # Penjaga langkah 3: semua siswa wajib terisi
    siswa_belum = [b['siswa'].nama_lengkap for b in baris if not b['status']]
    tampilkan_peringatan = False
    if langkah == 3 and (sesi is None or siswa_belum):
        langkah = 2
        tampilkan_peringatan = True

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
        'siswa_belum': siswa_belum,
        'tampilkan_peringatan': tampilkan_peringatan,
        'ringkasan': ringkasan,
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


# ===== FUNGSI LAMA: tombol "Simpan Permanen" -> cek lengkap, lalu ubah status jadi Selesai =====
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

    sesi = SesiAbsensi.objects.filter(kelas=kelas, tanggal=tanggal).first()
    terisi = set()
    if sesi:
        terisi = set(sesi.kehadiran.exclude(status='').values_list('siswa_id', flat=True))
    ada_yang_belum = kelas.siswa.filter(aktif=True).exclude(pk__in=terisi).exists()
    if sesi is None or ada_yang_belum:
        return redirect(alamat_absensi(kelas, tanggal, 3))

    sesi.status = SesiAbsensi.Status.SELESAI
    sesi.diisi_oleh = request.user
    sesi.save()
    # ✏️ DIUBAH (Revisi): langsung kembali ke Dashboard + pesan singkat (toast hijau)
    messages.success(request, f'Absensi Kelas {kelas.nama} tanggal {tanggal.day} {BULAN[tanggal.month - 1]} tersimpan.')
    return redirect('dashboard_guru')


# ===== FUNGSI BARU: daftar bulan dalam satu semester =====
# Semester 1 = Juli-Desember tahun pertama, Semester 2 = Januari-Juni tahun kedua
# Contoh: "2025/2026" Semester 1 -> [(2025, 7), (2025, 8), ..., (2025, 12)]
def bulan_semester(periode):
    try:
        tahun_awal = int(periode.tahun_ajaran.split('/')[0])
    except (ValueError, AttributeError, IndexError):
        return []
    if periode.semester == 1:
        return [(tahun_awal, b) for b in range(7, 13)]
    return [(tahun_awal + 1, b) for b in range(1, 7)]


# ===== FUNGSI BARU: tanggal pertama & terakhir sebuah bulan =====
def rentang_bulan(tahun, bulan):
    hari_terakhir = calendar.monthrange(tahun, bulan)[1]   # 28/29/30/31
    return datetime.date(tahun, bulan, 1), datetime.date(tahun, bulan, hari_terakhir)


# ===== FUNGSI BARU: membuat file Excel rekap (sama dengan tabel di layar) =====
def buat_excel(kelas, label_periode, kode_file, jumlah_hari, rekap):
    buku = Workbook()
    lembar = buku.active
    lembar.title = 'Rekap'

    lembar.append([f'Rekap Kehadiran Kelas {kelas.nama} - SDN 007 Loa Janan'])
    lembar.append([f'Periode: {label_periode} ({jumlah_hari} hari absen selesai)'])
    lembar.append([])
    lembar.append(['No', 'Nama Siswa', 'NIS', 'Hadir', 'Sakit', 'Izin', 'Alpa', '% Hadir'])
    for nomor, r in enumerate(rekap, start=1):
        lembar.append([
            nomor, r['siswa'].nama_lengkap, r['siswa'].nis,
            r['H'], r['S'], r['I'], r['A'],
            r['persen'] if r['persen'] is not None else '-',
        ])

    # Hiasan: judul tebal, baris kepala tabel hijau dengan tulisan putih
    lembar['A1'].font = Font(bold=True, size=14)
    for sel in lembar[4]:
        sel.font = Font(bold=True, color='FFFFFF')
        sel.fill = PatternFill('solid', fgColor='0F766E')
        sel.alignment = Alignment(horizontal='center')
    for kolom, lebar in {'A': 6, 'B': 32, 'C': 14, 'D': 10, 'E': 10, 'F': 10, 'G': 10, 'H': 10}.items():
        lembar.column_dimensions[kolom].width = lebar
    lembar.freeze_panes = 'A5'   # kepala tabel tetap terlihat saat di-scroll

    jawaban = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    jawaban['Content-Disposition'] = f'attachment; filename="Rekap_Absensi_{kelas.nama}_{kode_file}.xlsx"'
    buku.save(jawaban)
    return jawaban


# ===== FUNGSI BARU: halaman Riwayat & Rekap Absensi untuk guru =====
@login_required
def rekap_absensi(request):
    if request.user.peran != 'guru':
        return redirect('dashboard_admin')

    hari_ini = timezone.localdate()
    periode = Periode.objects.filter(aktif=True).first()
    daftar_kelas, kelas = pilih_kelas(request)

    pesan_blokir = ''
    if kelas is None:
        pesan_blokir = 'Anda belum terdaftar sebagai wali kelas. Silakan hubungi admin.'
    elif periode is None:
        pesan_blokir = 'Belum ada periode (tahun ajaran) yang aktif. Silakan hubungi admin.'

    # 1) Isi dropdown Periode: Bulan ini, bulan-bulan di semester aktif, Satu semester penuh
    daftar_bulan = bulan_semester(periode) if periode else []
    pilihan_periode = (
        [('bulan-ini', 'Bulan ini')]
        + [(f'{t}-{b:02d}', f'{BULAN[b - 1]} {t}') for t, b in daftar_bulan]
        + [('semester', 'Satu semester penuh')]
    )
    nilai_sah = {nilai for nilai, _ in pilihan_periode}
    periode_dipilih = request.GET.get('periode')
    if periode_dipilih not in nilai_sah:
        periode_dipilih = 'bulan-ini'   # default saat halaman pertama dibuka

    konteks = {
        'periode': periode,
        'daftar_kelas': daftar_kelas,
        'kelas': kelas,
        'pesan_blokir': pesan_blokir,
        'pilihan_periode': pilihan_periode,
        'periode_dipilih': periode_dipilih,
    }
    if pesan_blokir:
        return render(request, 'absensi/rekap_absensi.html', konteks)

    # 2) Ambil sesi absen kelas ini sesuai periode yang dipilih
    sesi_semua = SesiAbsensi.objects.filter(kelas=kelas)
    if periode_dipilih == 'semester':
        sesi_semua = sesi_semua.filter(periode=periode)
        label_periode = f'{periode.get_semester_display()} · {periode.tahun_ajaran}'
        kode_file = f'Semester{periode.semester}_{periode.tahun_ajaran.replace("/", "-")}'
    else:
        if periode_dipilih == 'bulan-ini':
            tahun, bulan = hari_ini.year, hari_ini.month
        else:
            tahun, bulan = (int(x) for x in periode_dipilih.split('-'))
        awal, akhir = rentang_bulan(tahun, bulan)
        sesi_semua = sesi_semua.filter(tanggal__range=(awal, akhir))
        label_periode = f'{BULAN[bulan - 1]} {tahun}'
        kode_file = f'{tahun}-{bulan:02d}'

    # 3) Rekap HANYA menghitung absen yang sudah Selesai
    sesi_selesai = sesi_semua.filter(status=SesiAbsensi.Status.SELESAI)
    jumlah_hari = sesi_selesai.count()

    # Hitung H/S/I/A per siswa sekaligus (Count + filter = "hitung yang statusnya ...")
    hitungan = (
        KehadiranSiswa.objects.filter(sesi__in=sesi_selesai)
        .values('siswa_id')
        .annotate(
            H=Count('pk', filter=Q(status='H')),
            S=Count('pk', filter=Q(status='S')),
            I=Count('pk', filter=Q(status='I')),
            A=Count('pk', filter=Q(status='A')),
        )
    )
    peta = {h['siswa_id']: h for h in hitungan}

    rekap = []
    for siswa in kelas.siswa.filter(aktif=True).order_by('nama_lengkap'):
        h = peta.get(siswa.pk, {})
        hadir, sakit, izin, alpa = h.get('H', 0), h.get('S', 0), h.get('I', 0), h.get('A', 0)
        total = hadir + sakit + izin + alpa
        # RUMUS SEMENTARA (menunggu konfirmasi Mba Anjar): Hadir / hari yang diabsen x 100
        persen = round(hadir * 100 / total) if total else None
        if persen is None:
            warna = ''
        elif persen >= 90:
            warna = 'baik'
        elif persen >= 75:
            warna = 'sedang'
        else:
            warna = 'kurang'
        rekap.append({'siswa': siswa, 'H': hadir, 'S': sakit, 'I': izin, 'A': alpa,
                      'persen': persen, 'warna': warna})

    # 4) Tombol Excel -> kirim file, bukan halaman
    if request.GET.get('unduh') == 'excel':
        return buat_excel(kelas, label_periode, kode_file, jumlah_hari, rekap)

    # 5) 4 kartu total + riwayat per hari (Draft juga ditampilkan, diberi label)
    ringkasan = [
        {'kode': kode, 'label': label, 'jumlah': sum(r[kode] for r in rekap)}
        for kode, label in KehadiranSiswa.Status.choices
    ]
    riwayat = sesi_semua.annotate(
        jml_h=Count('kehadiran', filter=Q(kehadiran__status='H')),
        jml_s=Count('kehadiran', filter=Q(kehadiran__status='S')),
        jml_i=Count('kehadiran', filter=Q(kehadiran__status='I')),
        jml_a=Count('kehadiran', filter=Q(kehadiran__status='A')),
    ).order_by('-tanggal')

    konteks.update({
        'label_periode': label_periode,
        'jumlah_hari': jumlah_hari,
        'rekap': rekap,
        'ringkasan': ringkasan,
        'riwayat': riwayat,
    })
    return render(request, 'absensi/rekap_absensi.html', konteks)