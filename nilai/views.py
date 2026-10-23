from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Max
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from master.models import Jadwal, Kelas, MataPelajaran, Periode
from .perhitungan import hitung_nilai_siswa

from .models import Nilai, Penilaian


def ambil_tugas_guru(guru, periode):
    """Daftar pasangan (kelas, mapel) yang diajar guru ini di periode aktif."""
    jadwal = (
        Jadwal.objects.filter(guru=guru, periode=periode)
        .select_related('kelas', 'mata_pelajaran')
        .order_by('kelas__nama', 'mata_pelajaran__nama')
    )
    tugas = []
    for j in jadwal:
        pasangan = (j.kelas, j.mata_pelajaran)
        if pasangan not in tugas:
            tugas.append(pasangan)
    return tugas


def cari_tugas_terpilih(tugas, kelas_id, mapel_id):
    """Cari pasangan kelas & mapel yang dipilih, tapi hanya dari tugas milik guru ini."""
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
    return f"{reverse('input_nilai')}?kelas={kelas_id}&mapel={mapel_id}&jenis={jenis}"


def baca_angka(teks):
    """Ubah teks isian jadi angka. Hasil: (angka, pesan_error)."""
    teks = teks.strip().replace(',', '.')
    if teks == '':
        return None, None
    try:
        angka = Decimal(teks)
    except InvalidOperation:
        return None, 'harus berupa angka'
    if angka < 0 or angka > 100:
        return None, 'harus di antara 0 sampai 100'
    return angka, None


@login_required
def input_nilai(request):
    if request.user.peran != 'guru':
        return redirect('dashboard_admin')

    periode = Periode.objects.filter(aktif=True).first()
    if periode is None:
        messages.error(request, 'Belum ada periode aktif. Hubungi admin.')
        return render(request, 'nilai/input_nilai.html', {'tugas': []})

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

    siswa_list = list(kelas.siswa.filter(aktif=True).order_by('nama_lengkap'))
    kolom_list = list(
        Penilaian.objects.filter(periode=periode, kelas=kelas, mata_pelajaran=mapel, jenis=jenis)
        .order_by('bab', 'tanggal', 'id')
    )
    tersimpan = {
        (n.penilaian_id, n.siswa_id): n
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
            messages.error(request, f'{len(kesalahan)} nilai belum benar. Perbaiki kotak yang ditandai merah, lalu simpan lagi.')
        else:
            for (kolom, siswa), angka in hasil.items():
                lama = tersimpan.get((kolom.id, siswa.id))
                if angka is None:
                    if lama:
                        lama.delete()
                elif lama:
                    if lama.angka != angka:
                        lama.angka = angka
                        lama.save()
                else:
                    Nilai.objects.create(penilaian=kolom, siswa=siswa, angka=angka)
            messages.success(request, 'Nilai berhasil disimpan.')
            return redirect(alamat_kembali(kelas.id, mapel.id, jenis))

    # ---------- SIAPKAN TABEL ----------
    baris_list = []
    for siswa in siswa_list:
        sel_list = []
        for kolom in kolom_list:
            nama_isian = f'nilai_{kolom.id}_{siswa.id}'
            if request.method == 'POST':
                isi = request.POST.get(nama_isian, '')
            else:
                lama = tersimpan.get((kolom.id, siswa.id))
                isi = rapikan_angka(lama.angka) if lama else ''
            sel_list.append({'nama': nama_isian, 'isi': isi, 'error': kesalahan.get(nama_isian)})
        baris_list.append({'siswa': siswa, 'sel_list': sel_list})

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
    if (kolom.kelas, kolom.mata_pelajaran) not in tugas:
        messages.error(request, 'Anda tidak berhak menghapus kolom ini.')
        return redirect('input_nilai')

    kelas_id, mapel_id, jenis = kolom.kelas_id, kolom.mata_pelajaran_id, kolom.jenis
    kolom.delete()
    messages.success(request, 'Kolom berhasil dihapus.')
    return redirect(alamat_kembali(kelas_id, mapel_id, jenis))


@login_required
def rekap_nilai(request):
    if request.user.peran != 'guru':
        return redirect('dashboard_admin')

    periode = Periode.objects.filter(aktif=True).first()
    tugas = ambil_tugas_guru(request.user, periode) if periode else []
    kelas_id = request.GET.get('kelas', '')
    mapel_id = request.GET.get('mapel', '')
    kelas, mapel = cari_tugas_terpilih(tugas, kelas_id, mapel_id)

    konteks = {
        'periode': periode,
        'tugas': tugas,
        'kelas_id': kelas_id,
        'mapel_id': mapel_id,
        'kelas': kelas,
        'mapel': mapel,
    }
    if kelas is None:
        return render(request, 'nilai/rekap_nilai.html', konteks)

    siswa_list = list(kelas.siswa.filter(aktif=True).order_by('nama_lengkap'))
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
        hasil = hitung_nilai_siswa(siswa, kelas, mapel, periode)
        nilai_st = [tersimpan.get((kolom.id, siswa.id)) for kolom in kolom_st]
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

    konteks.update({
        'kolom_st': kolom_st,
        'kolom_harian': kolom_harian,
        'baris_utama': baris_utama,
        'baris_harian': baris_harian,
        'jumlah_siswa': len(siswa_list),
        'jumlah_lengkap': jumlah_lengkap,
    })
    return render(request, 'nilai/rekap_nilai.html', konteks)


@login_required
def nilai_rapor(request):
    #siapa pun yang mengakses halaman ini, harus login dulu. Kalau bukan guru, langsung ke dashboard admin.
    if request.user.peran == 'admin':
        pilihan_kelas = Kelas.objects.all()                   # admin → semua kelas
    else:
        pilihan_kelas = request.user.kelas_perwalian.all()    # guru → kelas perwaliannya saja

    periode = Periode.objects.filter(aktif=True).first()
    kelas_id = request.GET.get('kelas', '')

    #wali kelas memegang 1 kelas lanngsung dipilih otomatis
    if not kelas_id and request.user.peran == 'admin' and pilihan_kelas.count() == 1:
        kelas_id = str(request.user.kelas.id)

    #ambil kelas yang dipilih, tapi hanya dari daftar pilihan_kelas
    kelas = pilihan_kelas.filter(id=kelas_id).first() if kelas_id.isdigit() else None

    konteks = {
        'periode': periode,
        'pilihan_kelas': pilihan_kelas,
        'kelas_id': kelas_id,
        'kelas': kelas,
        'hanya_memantau': request.user.peran == 'admin', #true kalau admin tampilkan keterangan "mode pntau"
    }
    if kelas is None or periode is None:
        return render(request, 'nilai/nilai_rapor.html', konteks)   

    # Mapel = semua mapel yang ada di JADWAL kelas ini pada periode aktif (siapa pun gurunya)
    # .distinct() supaya mapel yang muncul di beberapa hari jadwal cuma dihitung sekali
    mapel_list = list(
        MataPelajaran.objects.filter(jadwal__kelas=kelas, jadwal__periode=periode)
        .distinct()
        .order_by('nama')
    )
    siswa_list = list(kelas.siswa.filter(aktif=True).order_by('nama_lengkap'))

    baris_list = []
    lengkap_per_mapel = [0] * len(mapel_list)    # hitungan siswa yang TP-nya sudah ada, per mapel (mulai dari 0)
    for siswa in siswa_list:
        nilai_akhir_list = []
        # enumerate memberi nomor urut (0, 1, 2, ...) sekaligus mapel-nya
        for urutan, mapel in enumerate(mapel_list):
            hasil = hitung_nilai_siswa(siswa, kelas, mapel, periode)   # fungsi perhitungan yang sama dengan Rekap
            nilai_akhir_list.append(hasil['nilai_akhir'])
            if hasil['nilai_akhir'] is not None:
                lengkap_per_mapel[urutan] += 1     # tambah 1 di hitungan mapel ini
        baris_list.append({
            'siswa': siswa,
            'nilai_akhir_list': nilai_akhir_list,
            'lengkap': None not in nilai_akhir_list,   # lengkap kalau SEMUA mapel sudah ada TP-nya
        })

    konteks.update({
        # zip menggabungkan dua daftar berpasangan: (Matematika, 1), (IPA, 0), ...
        'kolom_mapel': list(zip(mapel_list, lengkap_per_mapel)),
        'baris_list': baris_list,
        'jumlah_siswa': len(siswa_list),
        'jumlah_lengkap': sum(1 for baris in baris_list if baris['lengkap']),
    })
    return render(request, 'nilai/nilai_rapor.html', konteks)