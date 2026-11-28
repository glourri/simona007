from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import PenggunaForm
from .models import User


# =====================================================================
# 🆕 BARU — HALAMAN KELOLA PENGGUNA (khusus admin)
# =====================================================================

def bukan_admin(request):
    """Penjaga pintu: True kalau yang membuka bukan admin."""
    return request.user.peran != 'admin'


def alamat_kembali(request):
    """Kembali ke halaman Kelola Pengguna dengan pencarian & filter yang tadi dipakai."""
    kembali = request.POST.get('kembali', '')
    return reverse('kelola_pengguna') + (kembali if kembali.startswith('?') else '')


def gabung_error(form):
    """Ubah semua error form jadi satu kalimat untuk pop-up merah."""
    pesan = []
    for nama_kolom, daftar_error in form.errors.items():
        label = form.fields[nama_kolom].label if nama_kolom in form.fields else ''
        pesan.append(f'{label}: {" ".join(daftar_error)}' if label else ' '.join(daftar_error))
    return ' '.join(pesan)


# 1. HALAMAN DAFTAR PENGGUNA (+ cari & filter peran)
@login_required
def kelola_pengguna(request):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    q = request.GET.get('q', '').strip()
    peran = request.GET.get('peran', '')
    daftar = User.objects.order_by('-is_active', 'peran', 'nama_lengkap')   # yang aktif di atas

    # ✏️ DIUBAH (Kajol): angka kecil di samping tab Semua / Guru / Administrator
    jumlah = {
        'semua': User.objects.count(),
        'guru': User.objects.filter(peran='guru').count(),
        'admin': User.objects.filter(peran='admin').count(),
    }
    if q:
        daftar = daftar.filter(Q(nama_lengkap__icontains=q) | Q(username__icontains=q) | Q(nip__icontains=q))
    if peran in ('admin', 'guru'):
        daftar = daftar.filter(peran=peran)

    konteks = {
        'menu_aktif': 'pengguna',                            # menu Kelola Pengguna di sidebar jadi hijau
        'daftar_pengguna': daftar,
        'q': q,
        'peran': peran,
        'pilihan_peran': User.Peran.choices,
        'jumlah': jumlah,
        'kembali': request.get_full_path().replace(reverse('kelola_pengguna'), '', 1),
    }
    return render(request, 'akun/kelola_pengguna.html', konteks)


# 2. SIMPAN: tambah akun baru ATAU ubah data akun lama
@login_required
@require_POST
def pengguna_simpan(request):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    pengguna_id = request.POST.get('id', '')
    pengguna = get_object_or_404(User, pk=pengguna_id) if pengguna_id.isdigit() else None

    # Admin tidak boleh menurunkan perannya sendiri jadi guru
    if pengguna == request.user and request.POST.get('peran') != 'admin':
        messages.error(request, 'Anda tidak bisa mengubah peran akun Anda sendiri.')
        return redirect(alamat_kembali(request))

    form = PenggunaForm(request.POST, instance=pengguna)
    if form.is_valid():
        akun = form.save(commit=False)                       # siapkan dulu, belum disimpan
        if pengguna is None:
            # Akun BARU: password awal = NIP (atau username kalau NIP kosong)
            akun.set_password(akun.password_awal())          # password disimpan dalam bentuk acak (hash)
            akun.wajib_ganti_password = True
            akun.save()
            # ✏️ DIUBAH (Lulu): catatan "(wajib diganti saat pertama login)" dihapus, cukup info pentingnya
            messages.success(request, f'Akun {akun.username} dibuat. Password awal: {akun.password_awal()}')
        else:
            akun.save()
            messages.success(request, f'Data akun {akun.username} diperbarui.')
    else:
        messages.error(request, 'Gagal menyimpan. ' + gabung_error(form))
    return redirect(alamat_kembali(request))


# 3. RESET PASSWORD ke password awal
@login_required
@require_POST
def pengguna_reset_password(request, pk):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    akun = get_object_or_404(User, pk=pk)
    akun.set_password(akun.password_awal())
    akun.wajib_ganti_password = True
    akun.save()
    messages.success(request, f'Password {akun.username} direset ke: {akun.password_awal()}')
    return redirect(alamat_kembali(request))


# 4. NONAKTIFKAN / AKTIFKAN LAGI
@login_required
@require_POST
def pengguna_ubah_status(request, pk):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    akun = get_object_or_404(User, pk=pk)
    if akun == request.user:
        messages.error(request, 'Anda tidak bisa menonaktifkan akun Anda sendiri.')
        return redirect(alamat_kembali(request))

    akun.is_active = not akun.is_active                      # dibalik: aktif <-> nonaktif
    akun.save(update_fields=['is_active'])
    status = 'diaktifkan kembali' if akun.is_active else 'dinonaktifkan'
    messages.success(request, f'Akun {akun.username} {status}.')
    return redirect(alamat_kembali(request))