from decimal import ROUND_DOWN, Decimal
from .models import Nilai, Penilaian

def potong_dua_decimal(angka):
    if angka is None:
        return None
    return angka.quantize(Decimal('0.01'), rounding = ROUND_DOWN)

def hitung_nilai_siswa(siswa, kelas, mata_pelajaran, periode):
    nilai_siswa = Nilai.objects.filter(
        siswa = siswa,
        penilaian__kelas=kelas,
        penilaian__mata_pelajaran=mata_pelajaran,
        penilaian__periode=periode,
    )

    daftar_st = list(
        nilai_siswa.filter(penilaian__jenis=Penilaian.Jenis.ST)
        .order_by('penilaian__bab')
        .values_list('angka', flat=True)
    )

    asts = nilai_siswa.filter(penilaian__jenis=Penilaian.Jenis.ASTS).values_list('angka', flat=True).first()
    asas = nilai_siswa.filter(penilaian__jenis=Penilaian.Jenis.ASAS).values_list('angka', flat=True).first()

    rata_st = sum(daftar_st) / len(daftar_st) if daftar_st else None
    if rata_st is None or asts is None or asas is None:
        nilai_akhir = None
    else:
        nilai_akhir =  (rata_st + asts +asas) / 3

    return{
        'daftar_st': daftar_st,
        'rata_st': rata_st,
        'asts': asts,
        'asas': asas,
        'nilai_akhir': potong_dua_decimal(nilai_akhir),
        'lengkap': nilai_akhir is not None
    }

    