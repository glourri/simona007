from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import NAMA_HARI, JadwalForm, KelasForm, MapelForm, SiswaForm
from .models import Jadwal, Kelas, MataPelajaran, Periode, Siswa

User = get_user_model()


# =====================================================================
# FUNGSI PEMBANTU
# =====================================================================

def bukan_admin(request):
    """True kalau yang membuka bukan admin (dipakai sebagai penjaga pintu)."""
    return request.user.peran != 'admin'


def alamat_kembali(request, tab):
    """Alamat kembali ke tab Data Master, lengkap dengan pencarian & filter yang tadi dipakai."""
    kembali = request.POST.get('kembali', '')
    if kembali.startswith('?'):                              # hanya terima "?tab=...&q=..." (aman)
        return reverse('data_master') + kembali
    return reverse('data_master') + f'?tab={tab}'


def gabung_error(form):
    """Ubah semua error form jadi satu kalimat, mis. 'NIS: ... sudah ada.'"""
    pesan = []
    for nama_kolom, daftar_error in form.errors.items():
        label = form.fields[nama_kolom].label if nama_kolom in form.fields else ''
        pesan.append(f'{label}: {" ".join(daftar_error)}' if label else ' '.join(daftar_error))
    return ' '.join(pesan)


# =====================================================================
# HALAMAN DATA MASTER (satu halaman, beberapa tab)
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
        'kembali': request.get_full_path().replace(reverse('data_master'), '', 1),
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
        })

    # ---------- TAB KELAS ----------
    elif tab == 'kelas':
        konteks.update({
            # annotate = tambahkan kolom hitungan: jumlah siswa AKTIF di tiap kelas
            'daftar_kelas': Kelas.objects.select_related('wali_kelas')
                            .annotate(jumlah_siswa=Count('siswa', filter=Q(siswa__aktif=True)))
                            .order_by('nama'),
            'pilihan_guru': User.objects.filter(peran='guru', is_active=True).order_by('nama_lengkap'),
        })

    # ---------- TAB MATA PELAJARAN ----------
    elif tab == 'mapel':
        konteks['daftar_mapel'] = (
            MataPelajaran.objects
            # jumlah KELAS berbeda yang punya jadwal mapel ini (distinct = tidak dihitung dobel)
            .annotate(jumlah_kelas=Count('jadwal__kelas', distinct=True))
            .order_by('nama')
        )

    # ---------- 🆕 TAB GURU (lihat saja; akun dibuat di Kelola Pengguna) ----------
    elif tab == 'guru':
        periode = Periode.objects.filter(aktif=True).first()
        daftar_guru = list(User.objects.filter(peran='guru').order_by('-is_active', 'nama_lengkap'))
        for guru in daftar_guru:
            # Kelas yang dia walikan
            guru.daftar_wali = [k.nama for k in guru.kelas_perwalian.all()]
            # Mapel + kelas yang dia ajar di periode aktif, mis. "Matematika 4A" (distinct = tidak dobel)
            guru.daftar_ajar = []
            if periode:
                pasangan = (Jadwal.objects.filter(guru=guru, periode=periode)
                            .values_list('mata_pelajaran__nama', 'kelas__nama')
                            .distinct().order_by('kelas__nama', 'mata_pelajaran__nama'))
                guru.daftar_ajar = [f'{mapel} {kelas}' for mapel, kelas in pasangan]
        konteks['daftar_guru'] = daftar_guru

    # ---------- TAB JADWAL (hanya periode aktif) ----------
    elif tab == 'jadwal':
        periode = Periode.objects.filter(aktif=True).first()
        kelas_id = request.GET.get('kelas', '')
        daftar = Jadwal.objects.none()
        if periode:
            daftar = (Jadwal.objects.filter(periode=periode)
                      .select_related('kelas', 'mata_pelajaran', 'guru')
                      .order_by('kelas__nama', 'hari', 'jam_mulai'))
            if kelas_id.isdigit():
                daftar = daftar.filter(kelas_id=kelas_id)
            daftar = list(daftar)
            for j in daftar:
                j.nama_hari = dict(NAMA_HARI).get(j.hari, j.hari)   # 1 -> 'Senin', 2 -> 'Selasa', dst.
        konteks.update({
            'periode': periode,
            'daftar_jadwal': daftar,
            'kelas_id': kelas_id,
            'pilihan_kelas': Kelas.objects.all(),
            'pilihan_mapel': MataPelajaran.objects.order_by('nama'),
            'pilihan_guru': User.objects.filter(peran='guru', is_active=True).order_by('nama_lengkap'),
            'pilihan_hari': NAMA_HARI,
        })

    return render(request, 'master/data_master.html', konteks)


# =====================================================================
# SISWA — simpan (tambah/ubah dari pop-up) & hapus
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
        messages.error(request, 'Gagal menyimpan. ' + gabung_error(form))

    return redirect(alamat_kembali(request, 'siswa'))


@login_required
@require_POST
def siswa_hapus(request, pk):
    # Siswa yang sudah punya nilai TIDAK boleh dihapus (PROTECT), karena nilai itu arsip sekolah.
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
    return redirect(alamat_kembali(request, 'siswa'))


# =====================================================================
# KELAS — simpan (tambah/ubah dari pop-up) & hapus
# =====================================================================

@login_required
@require_POST
def kelas_simpan(request):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    kelas_id = request.POST.get('id', '')
    kelas = get_object_or_404(Kelas, pk=kelas_id) if kelas_id.isdigit() else None
    form = KelasForm(request.POST, instance=kelas)

    if form.is_valid():
        kelas = form.save()
        aksi = 'diperbarui' if kelas_id else 'ditambahkan'
        messages.success(request, f'Kelas {kelas.nama} berhasil {aksi}.')
    else:
        messages.error(request, 'Gagal menyimpan. ' + gabung_error(form))

    # ✏️ DIUBAH (Kajol): kalau diubah dari halaman Edit Kelas (tombol "Ubah Kelas"),
    # kembali ke halaman itu lagi, bukan ke tabel tab Kelas
    if request.POST.get('dari') == 'detail' and kelas_id.isdigit():
        return redirect('kelas_detail', pk=kelas_id)
    return redirect(alamat_kembali(request, 'kelas'))


@login_required
@require_POST
def kelas_hapus(request, pk):
    # Kelas yang masih punya siswa atau jadwal TIDAK boleh dihapus (PROTECT).
    if bukan_admin(request):
        return redirect('dashboard_guru')

    kelas = get_object_or_404(Kelas, pk=pk)
    nama = kelas.nama
    try:
        kelas.delete()
        messages.success(request, f'Kelas {nama} berhasil dihapus.')
    except ProtectedError:
        messages.error(request, f'Kelas {nama} masih punya siswa, jadwal, atau nilai, jadi tidak bisa dihapus. '
                                'Pindahkan siswanya dulu.')
    return redirect(alamat_kembali(request, 'kelas'))


# =====================================================================
# HALAMAN DETAIL KELAS (= halaman "Edit Kelas"): daftar siswa + input siswa sekaligus
# =====================================================================

JUMLAH_BARIS_AWAL = 10        # banyaknya baris kosong saat halaman dibuka


def baca_jenis_kelamin(teks):
    """Terima 'L', 'P', 'Laki-laki', 'Perempuan' (huruf besar/kecil bebas). Hasil: 'L', 'P', atau None."""
    teks = teks.strip().lower()
    if teks in ('l', 'laki-laki', 'laki laki', 'lk'):
        return 'L'
    if teks in ('p', 'perempuan', 'pr'):
        return 'P'
    return None


@login_required
def kelas_detail(request, pk):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    kelas = get_object_or_404(Kelas.objects.select_related('wali_kelas'), pk=pk)
    baris_list = []                # isi tabel input (dipakai lagi kalau ada error)
    ada_error = False

    if request.method == 'POST':
        # Isian tabel dikirim sebagai daftar: nis=..&nis=..&nama=..&nama=..
        daftar_nis = request.POST.getlist('nis')
        daftar_nama = request.POST.getlist('nama')
        daftar_jk = request.POST.getlist('jk')

        nis_di_database = set(Siswa.objects.values_list('nis', flat=True))   # semua NIS yang sudah terpakai
        nis_di_form = set()
        siswa_baru = []

        # zip = jalan bersamaan di tiga daftar: baris ke-1, baris ke-2, dst.
        for nis, nama, jk in zip(daftar_nis, daftar_nama, daftar_jk):
            nis, nama = nis.strip(), nama.strip()
            if not nis and not nama:
                continue                                     # baris kosong dilewati
            jk_bersih = baca_jenis_kelamin(jk)
            pesan = []
            if not nis:
                pesan.append('NIS wajib diisi')
            elif nis in nis_di_database:
                pesan.append('NIS sudah terdaftar')
            elif nis in nis_di_form:
                pesan.append('NIS dobel di tabel ini')
            if not nama:
                pesan.append('Nama wajib diisi')
            if jk_bersih is None:
                pesan.append('L/P harus L atau P')
            nis_di_form.add(nis)

            baris_list.append({'nis': nis, 'nama': nama, 'jk': jk_bersih or jk, 'error': ', '.join(pesan)})
            if pesan:
                ada_error = True
            else:
                siswa_baru.append(Siswa(nis=nis, nama_lengkap=nama, jenis_kelamin=jk_bersih, kelas=kelas, aktif=True))

        if not baris_list:
            messages.error(request, 'Tabel masih kosong. Isi minimal satu siswa.')
        elif ada_error:
            # Ada yang salah -> TIDAK ADA yang disimpan, tabel ditampilkan lagi untuk dibetulkan
            messages.error(request, 'Belum disimpan. Perbaiki baris yang ditandai merah, lalu simpan lagi.')
        else:
            # transaction.atomic = semua tersimpan, atau tidak sama sekali (kalau di tengah jalan gagal)
            with transaction.atomic():
                Siswa.objects.bulk_create(siswa_baru)        # simpan banyak siswa sekaligus
            messages.success(request, f'{len(siswa_baru)} siswa berhasil ditambahkan ke kelas {kelas.nama}.')
            return redirect('kelas_detail', pk=kelas.pk)

    # Tambah baris kosong sampai minimal JUMLAH_BARIS_AWAL
    while len(baris_list) < JUMLAH_BARIS_AWAL:
        baris_list.append({'nis': '', 'nama': '', 'jk': 'L', 'error': ''})

    konteks = {
        'menu_aktif': 'data_master',
        'kelas': kelas,
        'daftar_siswa': kelas.siswa.order_by('-aktif', 'nama_lengkap'),
        'baris_list': baris_list,
        # ✏️ DIUBAH (Kajol): daftar guru untuk pilihan wali kelas di pop-up "Ubah Kelas"
        'pilihan_guru': User.objects.filter(peran='guru', is_active=True).order_by('nama_lengkap'),
    }
    return render(request, 'master/kelas_detail.html', konteks)


# =====================================================================
# MATA PELAJARAN — simpan & hapus
# =====================================================================

@login_required
@require_POST
def mapel_simpan(request):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    mapel_id = request.POST.get('id', '')
    mapel = get_object_or_404(MataPelajaran, pk=mapel_id) if mapel_id.isdigit() else None
    form = MapelForm(request.POST, instance=mapel)
    if form.is_valid():
        mapel = form.save()
        aksi = 'diperbarui' if mapel_id else 'ditambahkan'
        messages.success(request, f'Mata pelajaran {mapel.nama} berhasil {aksi}.')
    else:
        messages.error(request, 'Gagal menyimpan. ' + gabung_error(form))
    return redirect(alamat_kembali(request, 'mapel'))


@login_required
@require_POST
def mapel_hapus(request, pk):
    # Mapel yang sudah dipakai di jadwal atau sudah punya nilai TIDAK boleh dihapus (PROTECT)
    if bukan_admin(request):
        return redirect('dashboard_guru')

    mapel = get_object_or_404(MataPelajaran, pk=pk)
    nama = mapel.nama
    try:
        mapel.delete()
        messages.success(request, f'Mata pelajaran {nama} berhasil dihapus.')
    except ProtectedError:
        messages.error(request, f'{nama} sudah dipakai di jadwal atau sudah punya nilai, jadi tidak bisa dihapus.')
    return redirect(alamat_kembali(request, 'mapel'))


# =====================================================================
# JADWAL — simpan (dengan cek bentrok) & hapus
# =====================================================================

@login_required
@require_POST
def jadwal_simpan(request):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    periode = Periode.objects.filter(aktif=True).first()
    if periode is None:
        messages.error(request, 'Belum ada periode aktif. Atur dulu di menu Pengaturan.')
        return redirect(alamat_kembali(request, 'jadwal'))

    jadwal_id = request.POST.get('id', '')
    jadwal = get_object_or_404(Jadwal, pk=jadwal_id) if jadwal_id.isdigit() else Jadwal(periode=periode)
    form = JadwalForm(request.POST, instance=jadwal)       # cek bentrok ada di JadwalForm.clean()
    if form.is_valid():
        jadwal = form.save()
        aksi = 'diperbarui' if jadwal_id else 'ditambahkan'
        messages.success(request, f'Jadwal {jadwal.mata_pelajaran.nama} kelas {jadwal.kelas.nama} berhasil {aksi}.')
    else:
        messages.error(request, 'Gagal menyimpan. ' + gabung_error(form))
    return redirect(alamat_kembali(request, 'jadwal'))


@login_required
@require_POST
def jadwal_hapus(request, pk):
    if bukan_admin(request):
        return redirect('dashboard_guru')

    jadwal = get_object_or_404(Jadwal.objects.select_related('kelas', 'mata_pelajaran'), pk=pk)
    keterangan = f'{jadwal.mata_pelajaran.nama} kelas {jadwal.kelas.nama}'
    jadwal.delete()                                          # nilai yang sudah diinput TIDAK ikut terhapus
    messages.success(request, f'Jadwal {keterangan} dihapus.')
    return redirect(alamat_kembali(request, 'jadwal'))