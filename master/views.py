from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import SiswaForm
from .models import Jadwal, Kelas, MataPelajaran, Siswa

User = get_user_model()


# =====================================================================
# 🆕 BARU — FUNGSI PEMBANTU
# =====================================================================

def bukan_admin(request):
    """True kalau yang membuka bukan admin (dipakai sebagai penjaga pintu)."""
    return request.user.peran != 'admin'


def alamat_tab_siswa(request):
    """Alamat kembali ke tab Siswa, lengkap dengan pencarian & filter yang tadi dipakai."""
    kembali = request.POST.get('kembali', '')
    if kembali.startswith('?'):                              # hanya terima "?tab=...&q=..." (aman)
        return reverse('data_master') + kembali
    return reverse('data_master') + '?tab=siswa'


# =====================================================================
# 🆕 BARU — HALAMAN DATA MASTER (satu halaman, beberapa tab)
# =====================================================================

TAB_TERSEDIA = ['siswa', 'guru', 'kelas', 'mapel', 'jadwal']


@login_required
def data_master(request):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    tab = request.GET.get('tab', 'siswa')
    if tab not in TAB_TERSEDIA:
        tab = 'siswa'

    konteks = {
        'menu_aktif': 'data_master',                         # supaya menu Data Master di sidebar berwarna hijau
        'tab': tab,
        # Angka kecil di samping nama tab
        'jumlah': {
            'siswa': Siswa.objects.filter(aktif=True).count(),
            'guru': User.objects.filter(peran='guru', is_active=True).count(),
            'kelas': Kelas.objects.count(),
            'mapel': MataPelajaran.objects.count(),
            'jadwal': Jadwal.objects.count(),
        },
    }

    # ---------- TAB SISWA ----------
    if tab == 'siswa':
        q = request.GET.get('q', '').strip()                 # kata kunci pencarian
        kelas_id = request.GET.get('kelas', '')              # filter kelas
        daftar = Siswa.objects.select_related('kelas').order_by('kelas__nama', 'nama_lengkap')
        if q:
            # Q(...) | Q(...) = "ATAU": cocok di nama ATAU di NIS
            daftar = daftar.filter(Q(nama_lengkap__icontains=q) | Q(nis__icontains=q))
        if kelas_id.isdigit():
            daftar = daftar.filter(kelas_id=kelas_id)
        konteks.update({
            'daftar_siswa': daftar,
            'pilihan_kelas': Kelas.objects.all(),
            'q': q,
            'kelas_id': kelas_id,
            'form_siswa': SiswaForm(),                       # form kosong untuk pop-up
            'kembali': request.get_full_path().replace(reverse('data_master'), '', 1),
        })

    return render(request, 'master/data_master.html', konteks)


# =====================================================================
# 🆕 BARU — SIMPAN SISWA (dari pop-up: tambah baru ATAU ubah)
# =====================================================================

@login_required
@require_POST
def siswa_simpan(request):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    siswa_id = request.POST.get('id', '')
    # Ada id -> ubah siswa itu. Tidak ada id -> tambah siswa baru
    siswa = get_object_or_404(Siswa, pk=siswa_id) if siswa_id.isdigit() else None
    form = SiswaForm(request.POST, instance=siswa)

    if form.is_valid():
        siswa = form.save()
        aksi = 'diperbarui' if siswa_id else 'ditambahkan'
        messages.success(request, f'{siswa.nama_lengkap} berhasil {aksi}.')
    else:
        # Kumpulkan semua pesan error jadi satu kalimat, mis. "NIS: Siswa dengan NIS ini sudah ada."
        pesan = []
        for nama_kolom, daftar_error in form.errors.items():
            label = form.fields[nama_kolom].label if nama_kolom in form.fields else ''
            pesan.append(f'{label}: {" ".join(daftar_error)}')
        messages.error(request, 'Gagal menyimpan. ' + ' '.join(pesan))

    return redirect(alamat_tab_siswa(request))


# =====================================================================
# 🆕 BARU — HAPUS SISWA
# Siswa yang sudah punya nilai TIDAK boleh dihapus (datanya terkunci / PROTECT),
# karena nilai itu bagian dari arsip sekolah. Solusinya: nonaktifkan.
# =====================================================================

@login_required
@require_POST
def siswa_hapus(request, pk):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    siswa = get_object_or_404(Siswa, pk=pk)
    nama = siswa.nama_lengkap
    try:
        siswa.delete()
        messages.success(request, f'{nama} berhasil dihapus.')
    except ProtectedError:
        messages.error(request, f'{nama} sudah punya nilai, jadi tidak bisa dihapus. '
                                'Klik Ubah lalu hilangkan centang "Siswa aktif" untuk menonaktifkan.')
    return redirect(alamat_tab_siswa(request))
