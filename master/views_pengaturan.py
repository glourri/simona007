# =====================================================================
# 🆕 views_pengaturan.py — HALAMAN PENGATURAN (khusus admin)
# Isi: profil sekolah + daftar periode (tambah, ubah, aktifkan, hapus, salin jadwal)
# ✏️ DIUBAH (Kajol): + daftar HARI LIBUR (libur nasional, rapat guru, libur semester, dll.)
# =====================================================================
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from absensi.models import HariLibur

from .forms import PeriodeForm, ProfilSekolahForm
from .models import Jadwal, Periode, ProfilSekolah


class HariLiburForm(forms.ModelForm):
    """🆕 BARU (Kajol): form tambah/ubah hari libur di pop-up.
    Pengecekan 'tanggal selesai tidak boleh sebelum tanggal mulai' sudah ada di model (HariLibur.clean)."""
    class Meta:
        model = HariLibur
        fields = ['tanggal_mulai', 'tanggal_selesai', 'keterangan']


# ---------------------------------------------------------------------
# 🆕 FUNGSI BANTU
# ---------------------------------------------------------------------
def bukan_admin(request):
    """🆕 True kalau yang membuka BUKAN admin (dipakai sebagai penjaga pintu)."""
    return request.user.peran != 'admin'


def gabung_error(form):
    """✏️ Ambil pesan error PERTAMA saja untuk toast.
    Kenapa cuma satu? Periode dobel dicek dua kali (di forms.py dan aturan di model),
    jadi kalau semua digabung, pesannya muncul dobel dan pesan bawaan Django membingungkan."""
    for daftar in form.errors.values():
        return daftar[0]                                   # langsung kembalikan pesan pertama yang ketemu
    return 'Data tidak valid.'                             # cadangan, kalau tidak ada pesan sama sekali


# ---------------------------------------------------------------------
# 🆕 1. TAMPILKAN HALAMAN PENGATURAN
# ---------------------------------------------------------------------
@login_required
def pengaturan(request):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    # Daftar periode + hitungan jadwal & penilaian di tiap periode.
    # Hitungan ini dipakai untuk: info di tabel, dan menentukan boleh dihapus atau tidak.
    daftar_periode = (
        Periode.objects
        .annotate(
            jumlah_jadwal=Count('jadwal', distinct=True),
            jumlah_penilaian=Count('penilaian', distinct=True),
        )
        .order_by('-tahun_ajaran', '-semester')          # terbaru di atas
    )

    # 🆕 BARU (Kajol): daftar hari libur (terbaru di atas) + lama liburnya dalam hari
    daftar_libur = list(HariLibur.objects.order_by('-tanggal_mulai'))
    for libur in daftar_libur:
        libur.lama = (libur.tanggal_selesai - libur.tanggal_mulai).days + 1   # 17-17 Agu = 1 hari

    konteks = {
        'menu_aktif': 'pengaturan',                        # menu Pengaturan di sidebar jadi hijau
        'form_profil': ProfilSekolahForm(instance=ProfilSekolah.ambil()),   # form sudah terisi data sekolah
        'form_periode': PeriodeForm(),                     # form kosong untuk pop-up tambah periode
        'daftar_periode': daftar_periode,
        'pilihan_semester': Periode.Semester.choices,      # [(1, 'Semester 1'), (2, 'Semester 2')] untuk pop-up
        'daftar_libur': daftar_libur,                      # 🆕 BARU (Kajol)
    }
    return render(request, 'master/pengaturan.html', konteks)


# ---------------------------------------------------------------------
# 🆕 2. SIMPAN PROFIL SEKOLAH
# ---------------------------------------------------------------------
@login_required
@require_POST                                              # hanya boleh lewat tombol Simpan (POST)
def profil_sekolah_simpan(request):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    form = ProfilSekolahForm(request.POST, instance=ProfilSekolah.ambil())   # instance -> mengubah baris nomor 1
    if form.is_valid():
        form.save()
        messages.success(request, 'Profil sekolah berhasil disimpan.')
    else:
        messages.error(request, gabung_error(form))
    return redirect('pengaturan')


# ---------------------------------------------------------------------
# 🆕 3. TAMBAH / UBAH PERIODE (satu fungsi untuk dua-duanya)
# Kalau form membawa "id" -> ubah periode itu. Kalau tidak -> tambah baru.
# ---------------------------------------------------------------------
@login_required
@require_POST
def periode_simpan(request):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    periode_id = request.POST.get('id', '')
    periode = get_object_or_404(Periode, pk=periode_id) if periode_id.isdigit() else None

    form = PeriodeForm(request.POST, instance=periode)     # instance=None -> tambah baru
    if form.is_valid():
        baru = form.save()
        kata = 'diubah' if periode else 'ditambahkan'
        messages.success(request, f'Periode {baru} berhasil {kata}.')
    else:
        messages.error(request, gabung_error(form))
    return redirect('pengaturan')


# ---------------------------------------------------------------------
# 🆕 4. AKTIFKAN PERIODE
# Hanya boleh ada SATU periode aktif. Jadi: matikan semua dulu, baru nyalakan yang dipilih.
# ---------------------------------------------------------------------
@login_required
@require_POST
def periode_aktifkan(request, pk):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    periode = get_object_or_404(Periode, pk=pk)
    # transaction.atomic = dua perintah di bawah dianggap satu paket:
    # berhasil semua, atau batal semua (tidak mungkin ada 0 atau 2 periode aktif)
    with transaction.atomic():
        Periode.objects.update(aktif=False)
        periode.aktif = True
        periode.save()

    messages.success(request, f'Periode aktif sekarang: {periode}.')
    return redirect('pengaturan')


# ---------------------------------------------------------------------
# 🆕 5. HAPUS PERIODE (hanya kalau masih kosong)
# ---------------------------------------------------------------------
@login_required
@require_POST
def periode_hapus(request, pk):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    periode = get_object_or_404(Periode, pk=pk)

    if periode.aktif:
        messages.error(request, 'Periode yang sedang aktif tidak bisa dihapus. Aktifkan periode lain dulu.')
        return redirect('pengaturan')

    nama = str(periode)                                    # simpan namanya dulu, karena setelah dihapus datanya hilang
    try:
        periode.delete()
        messages.success(request, f'Periode {nama} berhasil dihapus.')
    except ProtectedError:
        # ProtectedError muncul kalau periode ini masih dipakai (punya jadwal / nilai / absensi)
        messages.error(request, f'Periode {nama} tidak bisa dihapus karena sudah punya jadwal atau nilai.')
    return redirect('pengaturan')


# ---------------------------------------------------------------------
# 🆕 6. SALIN JADWAL DARI PERIODE LAIN
# pk = periode TUJUAN (yang baru). Periode ASAL dipilih admin di dropdown.
# ---------------------------------------------------------------------
@login_required
@require_POST
def salin_jadwal(request, pk):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    tujuan = get_object_or_404(Periode, pk=pk)
    asal_id = request.POST.get('asal', '')
    asal = Periode.objects.filter(pk=asal_id).first() if asal_id.isdigit() else None

    # Pengecekan dulu, supaya jadwal tidak dobel atau tersalin ke dirinya sendiri
    if asal is None or asal == tujuan:
        messages.error(request, 'Pilih periode asal yang berbeda dari periode tujuan.')
        return redirect('pengaturan')
    if tujuan.jadwal.exists():
        messages.error(request, f'Periode {tujuan} sudah punya jadwal. Salin jadwal hanya untuk periode yang masih kosong.')
        return redirect('pengaturan')

    jadwal_asal = list(asal.jadwal.all())
    if not jadwal_asal:
        messages.error(request, f'Periode {asal} tidak punya jadwal untuk disalin.')
        return redirect('pengaturan')

    # Buat salinan: isinya sama persis, cuma periodenya diganti ke periode tujuan
    salinan = [
        Jadwal(
            periode=tujuan,
            guru_id=j.guru_id,
            kelas_id=j.kelas_id,
            mata_pelajaran_id=j.mata_pelajaran_id,
            hari=j.hari,
            jam_mulai=j.jam_mulai,
            jam_selesai=j.jam_selesai,
        )
        for j in jadwal_asal
    ]
    Jadwal.objects.bulk_create(salinan)                    # simpan semuanya sekaligus (lebih cepat)

    messages.success(request, f'{len(salinan)} jadwal dari {asal} berhasil disalin ke {tujuan}.')
    return redirect('pengaturan')


# ---------------------------------------------------------------------
# 🆕 BARU (Kajol) 7. TAMBAH / UBAH HARI LIBUR
# Tanggal yang masuk daftar ini:
#   - tidak bisa diisi absensinya oleh guru (Isi Absensi menolak)
#   - ditulis "Libur" (kotak pink) di Excel buku absen, dengan keterangannya di bawah tabel
# ---------------------------------------------------------------------
@login_required
@require_POST
def libur_simpan(request):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    libur_id = request.POST.get('id', '')
    libur = get_object_or_404(HariLibur, pk=libur_id) if libur_id.isdigit() else None

    form = HariLiburForm(request.POST, instance=libur)     # instance=None -> tambah baru
    if form.is_valid():
        baru = form.save()
        kata = 'diubah' if libur else 'ditambahkan'
        messages.success(request, f'Hari libur "{baru.keterangan}" berhasil {kata}.')
    else:
        messages.error(request, gabung_error(form))
    return redirect('pengaturan')


# ---------------------------------------------------------------------
# 🆕 BARU (Kajol) 8. HAPUS HARI LIBUR
# ---------------------------------------------------------------------
@login_required
@require_POST
def libur_hapus(request, pk):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    libur = get_object_or_404(HariLibur, pk=pk)
    nama = libur.keterangan
    libur.delete()
    messages.success(request, f'Hari libur "{nama}" dihapus.')
    return redirect('pengaturan')
