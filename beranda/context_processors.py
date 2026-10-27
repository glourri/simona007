from master.models import Periode    # pinjam tabel Periode dari app master (buatan Lulu)


# ===== FUNGSI BARU: menitipkan periode aktif ke SEMUA halaman =====
def periode_aktif(request):
    # Cari periode yang dicentang "Aktif".
    # .first() ambil satu saja; kalau belum ada, hasilnya kosong (None), TIDAK error.
    return {'periode_aktif': Periode.objects.filter(aktif=True).first()}