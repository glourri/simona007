from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Max, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from master.models import Jadwal, Kelas, MataPelajaran, Periode, Siswa

from .models import Nilai, Penilaian
from .perhitungan import hitung_nilai_siswa

# Tabel akun (User) milik app akun. Dipakai untuk daftar guru di filter Monitoring
User = get_user_model()


# =====================================================================
# FUNGSI PEMBANTU (dipakai oleh beberapa halaman)
# =====================================================================

def ambil_tugas_guru(guru, periode):
    """Daftar pasangan (kelas, mapel) yang diajar guru ini di periode aktif, dibaca dari tabel Jadwal."""
    jadwal = (
        Jadwal.objects.filter(guru=guru, periode=periode)
        .select_related('kelas', 'mata_pelajaran')          # ambil data kelas & mapel sekaligus
        .order_by('kelas__nama', 'mata_pelajaran__nama')
    )
    tugas = []
    for j in jadwal:
        pasangan = (j.kelas, j.mata_pelajaran)
        if pasangan not in tugas:                            # mapel yang jadwalnya beberapa hari cukup dicatat sekali
            tugas.append(pasangan)
    return tugas


def cari_tugas_terpilih(tugas, kelas_id, mapel_id):
    """Cari kelas & mapel yang dipilih, tapi HANYA dari tugas milik guru ini (supaya nggak bisa diakali lewat alamat)."""
    for kelas, mapel in tugas:
        if str(kelas.id) == kelas_id and str(mapel.id) == mapel_id:
            return kelas, mapel
    return None, None


def rapikan_angka(angka):
    """Tampilkan 70.00 sebagai 70 dan 85.50 sebagai 85.5."""
    teks = f'{angka:f}'
    if '.' in teks:
        teks = teks.rstrip('0').rstrip('.')
    return teks


def alamat_kembali(kelas_id, mapel_id, jenis):
    """Alamat untuk kembali ke tabel input nilai yang sama setelah simpan/tambah/hapus."""
    return f"{reverse('input_nilai')}?kelas={kelas_id}&mapel={mapel_id}&jenis={jenis}"


def baca_angka(teks):
    """Ubah teks isian jadi angka. Hasilnya pasangan: (angka, pesan_error)."""
    teks = teks.strip().replace(',', '.')                    # koma diubah jadi titik: 85,5 -> 85.5
    if teks == '':
        return None, None                                    # kosong = belum dinilai (BUKAN 0)
    try:
        angka = Decimal(teks)
    except InvalidOperation:
        return None, 'harus berupa angka'                    # contoh: "abc"
    if angka < 0 or angka > 100:
        return None, 'harus di antara 0 sampai 100'          # contoh: 120
    return angka, None


# =====================================================================
# HALAMAN GURU: INPUT NILAI
# =====================================================================

@login_required
def input_nilai(request):
    if request.user.peran != 'guru':                         # penjaga pintu: hanya guru
        return redirect('dashboard_admin')

    periode = Periode.objects.filter(aktif=True).first()
    if periode is None:
        messages.error(request, 'Belum ada periode aktif. Hubungi admin.')
        return render(request, 'nilai/input_nilai.html', {'tugas': []})

    # Baca pilihan guru. Saat Simpan, datanya datang lewat POST; saat memilih, lewat GET (alamat)
    tugas = ambil_tugas_guru(request.user, periode)
    data = request.POST if request.method == 'POST' else request.GET
    kelas_id = data.get('kelas', '')
    mapel_id = data.get('mapel', '')
    jenis = data.get('jenis', Penilaian.Jenis.ST)
    if jenis not in Penilaian.Jenis.values:
        jenis = Penilaian.Jenis.ST

    kelas, mapel = cari_tugas_terpilih(tugas, kelas_id, mapel_id)
    konteks = {
        'periode': periode,
        'tugas': tugas,
        'kelas_id': kelas_id,
        'mapel_id': mapel_id,
        'jenis': jenis,
        'pilihan_jenis': Penilaian.Jenis.choices,
        'kelas': kelas,
        'mapel': mapel,
    }
    if kelas is None:
        return render(request, 'nilai/input_nilai.html', konteks)

    # Data yang dibutuhkan tabel: siswa aktif, kolom penilaian, dan nilai yang sudah tersimpan
    siswa_list = list(kelas.siswa.filter(aktif=True).order_by('nama_lengkap'))
    kolom_list = list(
        Penilaian.objects.filter(periode=periode, kelas=kelas, mata_pelajaran=mapel, jenis=jenis)
        .order_by('bab', 'tanggal', 'id')
    )
    tersimpan = {
        (n.penilaian_id, n.siswa_id): n                      # kunci: (id kolom, id siswa)
        for n in Nilai.objects.filter(penilaian__in=kolom_list)
    }

    # ---------- SIMPAN (kalau tombol Simpan ditekan) ----------
    kesalahan = {}
    if request.method == 'POST':
        hasil = {}
        for kolom in kolom_list:
            for siswa in siswa_list:
                nama_isian = f'nilai_{kolom.id}_{siswa.id}'
                angka, pesan = baca_angka(request.POST.get(nama_isian, ''))
                if pesan:
                    kesalahan[nama_isian] = pesan
                hasil[(kolom, siswa)] = angka

        if kesalahan:
            # Ada yang salah -> TIDAK ADA yang disimpan, isian guru tetap ditampilkan untuk dibetulkan
            messages.error(request, f'{len(kesalahan)} nilai belum benar. Perbaiki kotak yang ditandai merah, lalu simpan lagi.')
        else:
            baru = diubah = dihapus = 0                      # BARU: penghitung untuk isi pesan pop-up
            for (kolom, siswa), angka in hasil.items():
                lama = tersimpan.get((kolom.id, siswa.id))
                if angka is None:
                    if lama:
                        lama.delete()                        # kotak dikosongkan -> nilai lama dihapus
                        dihapus += 1
                elif lama:
                    if lama.angka != angka:
                        lama.angka = angka                   # nilai berubah -> diperbarui
                        lama.save()
                        diubah += 1
                else:
                    Nilai.objects.create(penilaian=kolom, siswa=siswa, angka=angka)   # nilai baru
                    baru += 1

            # BARU: pesan pop-up menyebut apa saja yang berubah
            if baru + diubah + dihapus == 0:
                messages.info(request, 'Tidak ada nilai yang berubah.')                # ✏️ DIUBAH (Lulu): dipersingkat
            else:
                messages.success(request, 'Nilai berhasil disimpan.')                 # ✏️ DIUBAH (Lulu): tanpa rincian baru/diubah/dihapus
            return redirect(alamat_kembali(kelas.id, mapel.id, jenis))

    # ---------- SIAPKAN TABEL ----------
    baris_list = []
    for siswa in siswa_list:
        sel_list = []
        for kolom in kolom_list:
            nama_isian = f'nilai_{kolom.id}_{siswa.id}'
            if request.method == 'POST':
                isi = request.POST.get(nama_isian, '')       # tampilkan lagi apa yang diketik guru
            else:
                lama = tersimpan.get((kolom.id, siswa.id))
                isi = rapikan_angka(lama.angka) if lama else ''
            sel_list.append({'nama': nama_isian, 'isi': isi, 'error': kesalahan.get(nama_isian)})
        baris_list.append({'siswa': siswa, 'sel_list': sel_list})

    # Persentase terisi per kolom, contoh: 27/30 (90%)
    jumlah_siswa = len(siswa_list)
    for kolom in kolom_list:
        terisi = sum(1 for siswa in siswa_list if (kolom.id, siswa.id) in tersimpan)
        kolom.terisi = terisi
        kolom.persen = round(terisi * 100 / jumlah_siswa) if jumlah_siswa else 0

    konteks.update({
        'kolom_list': kolom_list,
        'baris_list': baris_list,
        'jumlah_siswa': jumlah_siswa,
    })
    return render(request, 'nilai/input_nilai.html', konteks)


@login_required
@require_POST
def tambah_kolom(request):
    if request.user.peran != 'guru':
        return redirect('dashboard_admin')

    periode = Periode.objects.filter(aktif=True).first()
    kelas_id = request.POST.get('kelas', '')
    mapel_id = request.POST.get('mapel', '')
    jenis = request.POST.get('jenis', '')
    kelas, mapel = cari_tugas_terpilih(ambil_tugas_guru(request.user, periode), kelas_id, mapel_id)
    if kelas is None or jenis not in Penilaian.Jenis.values:
        messages.error(request, 'Pilihan kelas, mapel, atau jenis tidak valid.')
        return redirect('input_nilai')

    sudah_ada = Penilaian.objects.filter(periode=periode, kelas=kelas, mata_pelajaran=mapel, jenis=jenis)
    bab = None
    if jenis == Penilaian.Jenis.ST:
        # Bab otomatis: bab terbesar yang sudah ada + 1 (kalau belum ada, mulai dari 1)
        bab_terakhir = sudah_ada.aggregate(terbesar=Max('bab'))['terbesar'] or 0
        bab = bab_terakhir + 1
    elif jenis in (Penilaian.Jenis.ASTS, Penilaian.Jenis.ASAS) and sudah_ada.exists():
        messages.error(request, 'Kolom ini sudah ada. ASTS dan ASAS hanya satu kali per semester.')
        return redirect(alamat_kembali(kelas.id, mapel.id, jenis))

    Penilaian.objects.create(
        periode=periode,
        kelas=kelas,
        mata_pelajaran=mapel,
        jenis=jenis,
        bab=bab,
        catatan=request.POST.get('catatan', '').strip(),
        dibuat_oleh=request.user,
    )
    messages.success(request, 'Kolom baru berhasil ditambahkan.')
    return redirect(alamat_kembali(kelas.id, mapel.id, jenis))


@login_required
@require_POST
def hapus_kolom(request, pk):
    if request.user.peran != 'guru':
        return redirect('dashboard_admin')

    kolom = get_object_or_404(Penilaian, pk=pk)
    tugas = ambil_tugas_guru(request.user, kolom.periode)
    if (kolom.kelas, kolom.mata_pelajaran) not in tugas:      # hanya boleh hapus kolom kelas/mapel yang dia ajar
        messages.error(request, 'Anda tidak berhak menghapus kolom ini.')
        return redirect('input_nilai')

    kelas_id, mapel_id, jenis = kolom.kelas_id, kolom.mata_pelajaran_id, kolom.jenis
    kolom.delete()                                           # semua nilai di kolom ini ikut terhapus (CASCADE)
    messages.success(request, 'Kolom berhasil dihapus.')
    return redirect(alamat_kembali(kelas_id, mapel_id, jenis))


# =====================================================================
# MESIN REKAP: dipakai Rekap guru, Rekap Nilai Sekolah (admin), dan Export Excel
# =====================================================================

def susun_rekap(kelas, mapel, periode, termasuk_nonaktif=False):
    """Susun tabel rekap satu kelas + satu mapel + satu periode.
    termasuk_nonaktif=True dipakai admin: siswa nonaktif tetap ditampilkan (dengan keterangan)."""
    siswa_qs = kelas.siswa.all() if termasuk_nonaktif else kelas.siswa.filter(aktif=True)
    siswa_list = list(siswa_qs.order_by('-aktif', 'nama_lengkap'))   # siswa aktif dulu, nonaktif di bawah

    semua_kolom = Penilaian.objects.filter(periode=periode, kelas=kelas, mata_pelajaran=mapel)
    kolom_st = list(semua_kolom.filter(jenis=Penilaian.Jenis.ST).order_by('bab'))
    kolom_harian = list(semua_kolom.filter(jenis=Penilaian.Jenis.HARIAN).order_by('tanggal', 'id'))
    ada_asts = semua_kolom.filter(jenis=Penilaian.Jenis.ASTS).exists()
    ada_asas = semua_kolom.filter(jenis=Penilaian.Jenis.ASAS).exists()

    tersimpan = {
        (n.penilaian_id, n.siswa_id): n.angka
        for n in Nilai.objects.filter(penilaian__in=semua_kolom)
    }

    baris_utama = []
    baris_harian = []
    jumlah_lengkap = 0
    for siswa in siswa_list:
        hasil = hitung_nilai_siswa(siswa, kelas, mapel, periode)       # rata-rata ST, ASTS, ASAS, TP
        nilai_st = [tersimpan.get((kolom.id, siswa.id)) for kolom in kolom_st]
        # Lengkap = TP bisa dihitung, semua kolom ST terisi, dan kolom ASTS & ASAS sudah ada
        lengkap = (
            hasil['lengkap']
            and None not in nilai_st
            and ada_asts
            and ada_asas
        )
        if lengkap:
            jumlah_lengkap += 1
        baris_utama.append({
            'siswa': siswa,
            'nilai_st': nilai_st,
            'hasil': hasil,
            'lengkap': lengkap,
        })
        baris_harian.append({
            'siswa': siswa,
            'nilai': [tersimpan.get((kolom.id, siswa.id)) for kolom in kolom_harian],
        })

    # Hasilnya satu "paket" (dict) yang siap dipakai template atau Excel
    return {
        'kolom_st': kolom_st,
        'kolom_harian': kolom_harian,
        'baris_utama': baris_utama,
        'baris_harian': baris_harian,
        'jumlah_siswa': len(siswa_list),
        'jumlah_lengkap': jumlah_lengkap,
    }


# =====================================================================
# ✏️ HALAMAN GURU: REKAP & RIWAYAT NILAI (gabungan Rekap Nilai + Nilai Rapor)
# Alur: pilih kelas -> tabel RINGKAS (nilai akhir per mapel) -> klik nama mapel -> tabel DETAIL
#   - Wali kelas : ringkasan berisi SEMUA mapel di kelasnya (termasuk mapel guru lain)
#   - Guru mapel : ringkasan berisi mapel yang DIA AJAR saja
# =====================================================================

@login_required
def rekap_nilai(request):
    if request.user.peran != 'guru':                         # penjaga pintu: hanya guru
        return redirect('dashboard_admin')

    periode = Periode.objects.filter(aktif=True).first()
    tugas = ambil_tugas_guru(request.user, periode) if periode else []

    # ---------- 1. KELAS YANG BOLEH DIPILIH ----------
    # Gabungan: kelas yang dia ajar (dari jadwal) + kelas yang dia walikan. set = tanpa dobel
    kelas_set = {kelas for kelas, mapel in tugas} | set(request.user.kelas_perwalian.all())
    pilihan_kelas = sorted(kelas_set, key=lambda k: k.nama)  # urutkan sesuai nama: 1A, 2A, 4A, ...

    kelas_id = request.GET.get('kelas', '')
    mapel_id = request.GET.get('mapel', '')

    # Belum memilih kelas? Pilihkan otomatis: kelas perwaliannya, atau satu-satunya kelas yang dia pegang
    if not kelas_id:
        perwalian = [k for k in pilihan_kelas if k.wali_kelas_id == request.user.id]
        if len(perwalian) == 1:
            kelas_id = str(perwalian[0].id)
        elif len(pilihan_kelas) == 1:
            kelas_id = str(pilihan_kelas[0].id)

    # Ambil kelas HANYA dari pilihan_kelas (supaya tidak bisa diakali lewat alamat)
    kelas = next((k for k in pilihan_kelas if str(k.id) == kelas_id), None)

    konteks = {
        'periode': periode,
        'pilihan_kelas': pilihan_kelas,
        'kelas_id': kelas_id,
        'kelas': kelas,
    }
    if kelas is None or periode is None:
        return render(request, 'nilai/rekap_nilai.html', konteks)

    # ---------- 2. MAPEL YANG DITAMPILKAN DI TABEL RINGKAS ----------
    adalah_wali = kelas.wali_kelas_id == request.user.id
    mapel_diajar = [mapel for k, mapel in tugas if k == kelas]          # mapel yang dia ajar di kelas ini
    if adalah_wali:
        # Wali kelas -> semua mapel di jadwal kelas ini (siapa pun gurunya)
        mapel_list = list(
            MataPelajaran.objects.filter(jadwal__kelas=kelas, jadwal__periode=periode)
            .distinct()
            .order_by('nama')
        )
    else:
        mapel_list = mapel_diajar                                       # guru mapel -> mapelnya sendiri saja

    # ---------- 3. ISI TABEL RINGKAS: nilai akhir tiap siswa di tiap mapel ----------
    siswa_list = list(kelas.siswa.filter(aktif=True).order_by('nama_lengkap'))
    baris_list = []
    lengkap_per_mapel = [0] * len(mapel_list)                # jumlah siswa yang nilai akhirnya sudah ada, per mapel
    for siswa in siswa_list:
        sel_list = []
        for urutan, mapel in enumerate(mapel_list):
            hasil = hitung_nilai_siswa(siswa, kelas, mapel, periode)
            sel_list.append({'mapel_id': mapel.id, 'nilai': hasil['nilai_akhir']})
            if hasil['nilai_akhir'] is not None:
                lengkap_per_mapel[urutan] += 1
        baris_list.append({
            'siswa': siswa,
            'sel_list': sel_list,
            'lengkap': all(sel['nilai'] is not None for sel in sel_list),   # lengkap kalau SEMUA mapel ada nilai akhirnya
        })

    # Nama guru pengampu tiap mapel (dari Jadwal), supaya wali kelas tahu harus menghubungi siapa
    guru_per_mapel = []
    for mapel in mapel_list:
        nama_guru = sorted({
            j.guru.nama_lengkap or j.guru.username
            for j in Jadwal.objects.filter(kelas=kelas, periode=periode, mata_pelajaran=mapel).select_related('guru')
        })
        guru_per_mapel.append(', '.join(nama_guru))

    # ---------- 4. TABEL DETAIL: muncul kalau sebuah mapel diklik ----------
    # Kalau cuma ada 1 mapel (umumnya guru mapel), detailnya langsung ditampilkan
    if not mapel_id and len(mapel_list) == 1:
        mapel_id = str(mapel_list[0].id)
    mapel = next((m for m in mapel_list if str(m.id) == mapel_id), None)   # hanya dari mapel yang boleh dilihat

    konteks.update({
        'adalah_wali': adalah_wali,
        # zip memasangkan tiga daftar: (Matematika, 5, 'Bu Siti'), (IPA, 0, 'Pak Budi'), ...
        'kolom_mapel': list(zip(mapel_list, lengkap_per_mapel, guru_per_mapel)),
        'baris_list': baris_list,
        'jumlah_siswa': len(siswa_list),
        'jumlah_lengkap': sum(1 for baris in baris_list if baris['lengkap']),
        'mapel': mapel,
        'mapel_id': mapel_id,
        'boleh_input': mapel is not None and mapel in mapel_diajar,   # tombol "Buka Input Nilai" hanya untuk mapel sendiri
    })
    if mapel is not None:
        konteks.update(susun_rekap(kelas, mapel, periode))   # pakai mesin rekap yang sama (siswa aktif saja)
    return render(request, 'nilai/rekap_nilai.html', konteks)


# =====================================================================
# ✏️ NILAI RAPOR: halamannya sudah digabung ke Rekap & Riwayat Nilai.
# Alamat lama /rapor/ tetap ada supaya link lama tidak error -> dialihkan otomatis.
# =====================================================================

@login_required
def nilai_rapor(request):
    if request.user.peran == 'admin':
        return redirect('rekap_sekolah')                    # admin punya halaman sendiri: Rekap Nilai Sekolah
    alamat = reverse('rekap_nilai')
    if request.GET.get('kelas'):
        alamat += f"?kelas={request.GET['kelas']}"          # bawa pilihan kelas kalau ada
    return redirect(alamat)


# =====================================================================
# HALAMAN ADMIN: MONITORING NILAI
# =====================================================================

@login_required
def monitoring_nilai(request):
    # Halaman ini khusus admin. Guru yang membuka dilempar ke dashboard guru
    if request.user.peran != 'admin':
        return redirect('dashboard_guru')

    periode = Periode.objects.filter(aktif=True).first()
    # ✏️ menu_aktif -> menu "Monitoring Nilai" di sidebar admin jadi hijau
    konteks = {'periode': periode, 'menu_aktif': 'monitoring_nilai'}
    if periode is None:
        return render(request, 'nilai/monitoring_nilai.html', konteks)

    # ---------- 1. BACA FILTER DARI ALAMAT (contoh: ?guru=2&kelas=1) ----------
    # .get('guru', '') artinya: ambil isian "guru"; kalau nggak ada, pakai teks kosong
    filter_aktif = {
        'tanggal': request.GET.get('tanggal', ''),
        'guru': request.GET.get('guru', ''),
        'kelas': request.GET.get('kelas', ''),
        'mapel': request.GET.get('mapel', ''),
        'jenis': request.GET.get('jenis', ''),
    }

    # Ambil semua penilaian WAJIB (ST, ASTS, ASAS) di periode aktif. Nilai harian dikecualikan (opsional)
    penilaian_list = (
        Penilaian.objects.filter(periode=periode)
        .exclude(jenis=Penilaian.Jenis.HARIAN)
        .select_related('kelas', 'mata_pelajaran', 'dibuat_oleh')   # ambil data kelas/mapel/guru sekaligus
        # annotate = tempelkan "kolom hitungan" bernama terisi:
        # jumlah nilai di penilaian ini, khusus milik siswa yang masih aktif
        .annotate(terisi=Count('daftar_nilai', filter=Q(daftar_nilai__siswa__aktif=True)))
        .order_by('-tanggal', 'kelas__nama', 'mata_pelajaran__nama', 'jenis', 'bab')   # tanda - = terbaru dulu
    )

    # Terapkan filter yang diisi admin. Yang kosong diabaikan.
    # Dropdown mengirim ID (angka); .isdigit() memastikan isinya angka supaya isian aneh nggak bikin error
    if filter_aktif['tanggal']:
        penilaian_list = penilaian_list.filter(tanggal=filter_aktif['tanggal'])
    if filter_aktif['guru'].isdigit():
        penilaian_list = penilaian_list.filter(dibuat_oleh_id=filter_aktif['guru'])
    if filter_aktif['kelas'].isdigit():
        penilaian_list = penilaian_list.filter(kelas_id=filter_aktif['kelas'])
    if filter_aktif['mapel'].isdigit():
        penilaian_list = penilaian_list.filter(mata_pelajaran_id=filter_aktif['mapel'])
    if filter_aktif['jenis']:
        penilaian_list = penilaian_list.filter(jenis=filter_aktif['jenis'])

    # ---------- 2. HITUNG PROGRES TIAP PENILAIAN ----------
    # Jumlah siswa aktif per kelas, dibentuk jadi dict: {id_kelas_4A: 30, id_kelas_1A: 25}
    jumlah_siswa_per_kelas = dict(
        Siswa.objects.filter(aktif=True).values('kelas').annotate(jumlah=Count('id')).values_list('kelas', 'jumlah')
    )
    baris_list = []
    for penilaian in penilaian_list:
        total = jumlah_siswa_per_kelas.get(penilaian.kelas_id, 0)            # total siswa di kelas penilaian ini
        persen = round(penilaian.terisi * 100 / total) if total else 0       # hindari pembagian dengan nol
        baris_list.append({
            'penilaian': penilaian,
            'terisi': penilaian.terisi,
            'total': total,
            'persen': persen,
            'lengkap': total > 0 and penilaian.terisi >= total,              # lengkap kalau semua siswa sudah dinilai
        })

    # ---------- 3. MAPEL DI JADWAL YANG BELUM PUNYA PENILAIAN SAMA SEKALI ----------
    # set = kumpulan tanpa duplikat. Isinya pasangan (id_kelas, id_mapel) yang SUDAH punya penilaian
    sudah_ada = set(
        Penilaian.objects.filter(periode=periode).values_list('kelas_id', 'mata_pelajaran_id')
    )
    belum_mulai = []
    sudah_dicatat = set()          # supaya mapel yang jadwalnya beberapa hari cuma dicatat sekali
    for jadwal in Jadwal.objects.filter(periode=periode).select_related('guru', 'kelas', 'mata_pelajaran'):
        pasangan = (jadwal.kelas_id, jadwal.mata_pelajaran_id)
        if pasangan not in sudah_ada and pasangan not in sudah_dicatat:
            sudah_dicatat.add(pasangan)
            belum_mulai.append(jadwal)

    konteks.update({
        'filter_aktif': filter_aktif,
        'baris_list': baris_list,
        'jumlah_belum_lengkap': sum(1 for baris in baris_list if not baris['lengkap']),
        'belum_mulai': belum_mulai,
        # Pilihan untuk dropdown filter
        'pilihan_guru': User.objects.filter(peran='guru').order_by('nama_lengkap'),
        'pilihan_kelas': Kelas.objects.all(),
        'pilihan_mapel': MataPelajaran.objects.all().order_by('nama'),
        'pilihan_jenis': [(nilai, label) for nilai, label in Penilaian.Jenis.choices if nilai != Penilaian.Jenis.HARIAN],
    })
    return render(request, 'nilai/monitoring_nilai.html', konteks)


# =====================================================================
# HALAMAN ADMIN: REKAP NILAI SEKOLAH
# =====================================================================

@login_required
def rekap_sekolah(request):
    if request.user.peran != 'admin':
        return redirect('dashboard_guru')

    # Admin boleh memilih periode mana saja (termasuk semester lalu). Default: periode aktif
    pilihan_periode = Periode.objects.all()
    periode_id = request.GET.get('periode', '')
    if periode_id.isdigit():
        periode = pilihan_periode.filter(id=periode_id).first()
    else:
        periode = pilihan_periode.filter(aktif=True).first()

    kelas_id = request.GET.get('kelas', '')
    mapel_id = request.GET.get('mapel', '')
    kelas = Kelas.objects.filter(id=kelas_id).first() if kelas_id.isdigit() else None
    mapel = MataPelajaran.objects.filter(id=mapel_id).first() if mapel_id.isdigit() else None

    konteks = {
        'menu_aktif': 'rekap_nilai',                       # ✏️ harus 'rekap_nilai' (sesuai base_admin.html) supaya menu hijau
        'pilihan_periode': pilihan_periode,
        'pilihan_kelas': Kelas.objects.all(),
        'pilihan_mapel': MataPelajaran.objects.all().order_by('nama'),
        'periode': periode,
        'kelas': kelas,
        'mapel': mapel,
    }
    # Tabel baru disusun kalau periode, kelas, dan mapel sudah dipilih semua
    if periode and kelas and mapel:
        konteks.update(susun_rekap(kelas, mapel, periode, termasuk_nonaktif=True))
    return render(request, 'nilai/rekap_sekolah.html', konteks)


# =====================================================================
# DIUBAH (lulu): UNDUH NILAI EXCEL (dipakai guru dan admin)
# isi file:
# - sheet ringkasan : nilai akhir semua mapel dalam satu tabel
# - 1 sheet per mapel : ST per bab, ASTS, ASAS, nilai akhir lalu nilai harian
# -nilai yangbelum diisi dtulis sel kosong bukan 0
#
# siapa dpat apa:
# - wali kelas : ringkasan + semua mapel kelasnya (periode aktif)
# - guru mapel : mapel yang dia ajar di kelas itu
# - admin : pilih periode + kelas = rignkasan + semua mapel, kalau memilih satu mapel = mapel itu saja
# =====================================================================


from .perhitungan import potong_dua_decimal #untuk memotong rata rata
WARNA_KEPALA = PatternFill('solid', fgColor='DDEFE8') #hijai muda kepala kolom nilai rapor
WARNA_HARIAN = PatternFill('solid', fgColor='EEEEEE') #abu muda kepala kolom nilai harian


def nama_sheet_aman(nama, sudah_dipakai):
    """Nama sheet maksimal 31 huruf, tidak boleh berisi : \ / ? * [ ] dan tidak boleh dobel. Kalau dobel, tambahkan (2), (3), dst."""
    for huruf in '/\\?*[]:':
        nama = nama.replace(huruf, '-')
    nama = nama[:31] or 'Sheet'
    dasar, nomor = nama, 2
    while nama in sudah_dipakai:                          # kembar -> diberi nomor, contoh "IPAS (2)"
        akhiran = f' ({nomor})'
        nama = dasar[:31 - len(akhiran)] + akhiran
        nomor += 1
    sudah_dipakai.add(nama)
    return nama

def gaya_kepala(sel, warna):
    """gaya kepala tabel: huruf tebal, diberi warna latar, rata tengah"""
    sel.font = Font(bold=True)
    sel.fill = warna
    sel.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

def isi_sheet_ringkasan(ws, kelas, mapel_list, periode, termasuk_nonaktif):
    """Sheet ringkasan : nilai akhir semua mapel dalam satu tabel."""
    ws.append([f'Ringkasan Nilai Akhir - Kelas {kelas.nama}'])
    ws.append([f'Periode: {periode}'])
    ws.append([])
    ws['A1'].font = Font(bold=True, size=14)

    kepala = ['No', 'NIS', 'Nama Siswa'] + [mapel.nama for mapel in mapel_list] + ['Status']
    if termasuk_nonaktif:
        kepala.append('Keterangan') #admin tandai siswa nonaktif
    ws.append(kepala)
    for sel in ws[ws.max_row]:
        gaya_kepala(sel, WARNA_KEPALA)

    # siswa : guru > yang aktif saja. admin > semua, yanng aktif di atas (sama seperti di layar)
    siswa_qs = kelas.siswa.all() if termasuk_nonaktif else kelas.siswa.filter(aktif=True)
    for nomor, siswa in enumerate(siswa_qs.order_by('-aktif', 'nama_lengkap'), start=1):
        # Nilai akhir tiap mapel dihitung dengan rumus yang sama dengan halaman Rekap
        nilai = [hitung_nilai_siswa(siswa, kelas, mapel, periode)['nilai_akhir'] for mapel in mapel_list]
        status = 'Lengkap' if all(n is not None for n in nilai) else 'Belum lengkap'
        isi = [nomor, siswa.nis, siswa.nama_lengkap] + nilai + [status]
        if termasuk_nonaktif:
            isi.append('' if siswa.aktif else 'Nonaktif')
        ws.append(isi)

        ws.column_dimensions['A'].width = 5
    ws.column_dimensions['B'].width = 14
    ws.column_dimensions['C'].width = 28
    for nomor_kolom in range(4, len(kepala) + 1):
        ws.column_dimensions[get_column_letter(nomor_kolom)].width = 15
    ws.freeze_panes = 'D5'                               # kepala tabel & nama siswa tetap terlihat saat digeser

    ws.append([])
    ws.append(['Sel kosong = nilai akhir mapel itu belum lengkap (ST, ASTS, atau ASAS belum ada).'])

def isi_sheet_mapel(ws, kelas, mapel, periode, termasuk_nonaktif):
    """🆕 Satu sheet = satu mapel. Datanya dari susun_rekap, mesin yang sama dengan tabel di layar."""
    rekap = susun_rekap(kelas, mapel, periode, termasuk_nonaktif=termasuk_nonaktif)

    # Nama guru pengampu dari Jadwal (kalau beberapa guru, dipisah koma)
    nama_guru = ', '.join(sorted({
        j.guru.nama_lengkap or j.guru.username
        for j in Jadwal.objects.filter(kelas=kelas, periode=periode, mata_pelajaran=mapel).select_related('guru')
    }))

    # 1. Judul di atas tabel
    ws.append([f'Rekap Nilai {mapel.nama} - Kelas {kelas.nama}'])
    ws.append([f'Periode: {periode}'])
    ws.append([f'Guru pengampu: {nama_guru or "-"}'])
    ws.append([])
    ws['A1'].font = Font(bold=True, size=14)

    # 2. Kepala tabel. Kiri = komponen nilai rapor, kanan = nilai harian (dipisah 1 kolom kosong)
    kiri = ['No', 'NIS', 'Nama Siswa']
    kiri += [f'ST Bab {kolom.bab}' for kolom in rekap['kolom_st']]
    kiri += ['Rata-rata ST', 'ASTS/PTS', 'ASAS/AAS', 'Nilai Akhir', 'Status']
    if termasuk_nonaktif:
        kiri.append('Keterangan')                        # admin: tandai siswa nonaktif
    kanan = []
    for kolom in rekap['kolom_harian']:
        judul = f'Harian {kolom.tanggal:%d/%m}'           # contoh: "Harian 12/11"
        if kolom.catatan:
            judul += f'\n{kolom.catatan}'                 # catatan guru di baris kedua, contoh "Latihan soal"
        kanan.append(judul)
    pemisah = [None] if kanan else []
    ws.append(kiri + pemisah + kanan)

    baris_kepala = ws.max_row
    for nomor_kolom, sel in enumerate(ws[baris_kepala], start=1):
        if nomor_kolom <= len(kiri):
            gaya_kepala(sel, WARNA_KEPALA)               # kolom nilai rapor: hijau
        elif nomor_kolom > len(kiri) + 1:
            gaya_kepala(sel, WARNA_HARIAN)               # kolom nilai harian: abu

    # 3. Isi: satu baris per siswa
    for nomor, (utama, harian) in enumerate(zip(rekap['baris_utama'], rekap['baris_harian']), start=1):
        hasil = utama['hasil']
        siswa = utama['siswa']
        isi = [nomor, siswa.nis, siswa.nama_lengkap]
        isi += utama['nilai_st']                         # None = belum diisi -> sel kosong
        isi += [potong_dua_decimal(hasil['rata_st']), hasil['asts'], hasil['asas'], hasil['nilai_akhir']]
        isi += ['Lengkap' if utama['lengkap'] else 'Belum lengkap']
        if termasuk_nonaktif:
            isi.append('' if siswa.aktif else 'Nonaktif')
        if kanan:
            isi += [None] + harian['nilai']
        ws.append(isi)

    # 4. Lebar kolom, kunci kepala tabel, catatan rumus
    ws.column_dimensions['A'].width = 5
    ws.column_dimensions['B'].width = 14
    ws.column_dimensions['C'].width = 28
    for nomor_kolom in range(4, len(kiri) + len(pemisah) + len(kanan) + 1):
        ws.column_dimensions[get_column_letter(nomor_kolom)].width = 13
    ws.row_dimensions[baris_kepala].height = 32          # kepala tabel 2 baris (untuk catatan harian)
    ws.freeze_panes = ws.cell(row=baris_kepala + 1, column=4)

    ws.append([])
    ws.append(['Nilai Akhir = (rata-rata ST + ASTS + ASAS) / 3, dua angka di belakang koma tanpa pembulatan.'])
    if kanan:
        ws.append(['Nilai Harian (kolom abu) hanya catatan perkembangan, TIDAK dihitung ke Nilai Akhir.'])


def buat_excel_nilai(kelas, mapel_list, periode, pakai_ringkasan, termasuk_nonaktif):
    """🆕 PEMBUAT FILE (dipakai guru & admin): susun Workbook lalu kirim ke browser sebagai unduhan."""
    wb = Workbook()
    wb.remove(wb.active)                                 # buang sheet kosong bawaan, semua sheet dibuat di bawah
    nama_terpakai = set()
    if pakai_ringkasan:
        ws = wb.create_sheet(nama_sheet_aman('Ringkasan', nama_terpakai))
        isi_sheet_ringkasan(ws, kelas, mapel_list, periode, termasuk_nonaktif)
    for mapel in mapel_list:
        ws = wb.create_sheet(nama_sheet_aman(mapel.nama, nama_terpakai))
        isi_sheet_mapel(ws, kelas, mapel, periode, termasuk_nonaktif)

    # Nama file. 1 mapel -> nama mapel ikut ditulis
    bagian_mapel = f'_{mapel_list[0].nama}' if len(mapel_list) == 1 else ''
    nama_file = f'Nilai_Kelas_{kelas.nama}{bagian_mapel}_{periode.tahun_ajaran}_Smt{periode.semester}.xlsx'
    nama_file = nama_file.replace(' ', '_').replace('/', '-')   # "/" tidak boleh ada di nama file

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{nama_file}"'
    wb.save(response)                                    # tulis isi Excel langsung ke response
    return response


@login_required
def export_nilai_guru(request):
    """🆕 GURU: tombol "Unduh Excel" di halaman Rekap & Riwayat Nilai (periode aktif)."""
    if request.user.peran != 'guru':                     # penjaga pintu: hanya guru
        return redirect('dashboard_admin')

    periode = Periode.objects.filter(aktif=True).first()
    if periode is None:
        messages.error(request, 'Belum ada periode aktif. Hubungi admin.')
        return redirect('rekap_nilai')

    # Kelas yang boleh diunduh = sama dengan pilihan kelas di halaman Rekap (tidak bisa diakali lewat alamat)
    tugas = ambil_tugas_guru(request.user, periode)
    kelas_boleh = {kelas for kelas, mapel in tugas} | set(request.user.kelas_perwalian.all())
    kelas_id = request.GET.get('kelas', '')
    kelas = next((k for k in kelas_boleh if str(k.id) == kelas_id), None)
    if kelas is None:
        messages.error(request, 'Pilih kelas dulu sebelum mengunduh Excel.')
        return redirect('rekap_nilai')

    # Wali kelas -> semua mapel di jadwal kelas ini. Guru mapel -> mapelnya sendiri
    adalah_wali = kelas.wali_kelas_id == request.user.id
    if adalah_wali:
        mapel_list = list(
            MataPelajaran.objects.filter(jadwal__kelas=kelas, jadwal__periode=periode)
            .distinct()
            .order_by('nama')
        )
    else:
        mapel_list = [mapel for k, mapel in tugas if k == kelas]
    if not mapel_list:
        messages.error(request, 'Belum ada mapel di jadwal kelas ini, jadi belum ada nilai yang bisa diunduh.')
        return redirect(f"{reverse('rekap_nilai')}?kelas={kelas.id}")

    return buat_excel_nilai(kelas, mapel_list, periode, pakai_ringkasan=adalah_wali, termasuk_nonaktif=False)


@login_required
def export_rekap_sekolah(request):
    """✏️ DIUBAH (Lulu) ADMIN: unduh Excel dari halaman Rekap Nilai Sekolah. Formatnya sekarang sama dengan guru."""
    if request.user.peran != 'admin':                    # penjaga pintu: khusus admin
        return redirect('dashboard_guru')

    # Baca pilihan dari alamat (?periode=..&kelas=..&mapel=..). Mapel boleh kosong
    periode_id = request.GET.get('periode', '')
    kelas_id = request.GET.get('kelas', '')
    mapel_id = request.GET.get('mapel', '')
    periode = Periode.objects.filter(id=periode_id).first() if periode_id.isdigit() else None
    kelas = Kelas.objects.filter(id=kelas_id).first() if kelas_id.isdigit() else None
    mapel = MataPelajaran.objects.filter(id=mapel_id).first() if mapel_id.isdigit() else None

    if not (periode and kelas):
        messages.error(request, 'Pilih periode dan kelas dulu sebelum mengunduh Excel.')
        return redirect('rekap_sekolah')

    if mapel:
        # Sudah memilih 1 mapel -> file berisi mapel itu saja (sama dengan tabel di layar)
        return buat_excel_nilai(kelas, [mapel], periode, pakai_ringkasan=False, termasuk_nonaktif=True)

    # Belum memilih mapel -> semua mapel kelas itu: yang ada di jadwal ATAU yang sudah punya nilai
    # (periode lama bisa saja jadwalnya sudah berubah, tapi nilainya tetap ada)
    mapel_list = list(
        MataPelajaran.objects.filter(
            Q(jadwal__kelas=kelas, jadwal__periode=periode) | Q(penilaian__kelas=kelas, penilaian__periode=periode)
        )
        .distinct()
        .order_by('nama')
    )
    if not mapel_list:
        messages.error(request, f'Kelas {kelas.nama} belum punya mapel atau nilai di periode {periode}.')
        return redirect(f"{reverse('rekap_sekolah')}?periode={periode.id}&kelas={kelas.id}")

    return buat_excel_nilai(kelas, mapel_list, periode, pakai_ringkasan=True, termasuk_nonaktif=True)