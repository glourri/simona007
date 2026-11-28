# =====================================================================
# 🆕 nilai/impor_april.py - PEMBACA file nilai April (tanpa database, jadi gampang dites)
# Satu file Excel = satu semester. Satu sheet = satu mata pelajaran.
#   Baris 1 : judul kolom (NAMA, [kolom TP...], ASTS, ASAS, Rapor, No)
#   Baris 2 : nama TP (TP 1, TP 2, ...) kalau ada
#   Baris 3+: satu siswa per baris
# Kolom TP dijadikan nilai ST (Sumatif Tes). Kolom "Rapor" tidak dimasukkan sebagai nilai akhir
# (SIMONA menghitung sendiri); isinya hanya dipakai mengisi ST kalau file tidak punya kolom TP.
# =====================================================================
from decimal import Decimal, InvalidOperation

import openpyxl

# nama sheet di Excel (huruf kecil) -> nama mata pelajaran di SIMONA
# Mulok dan Koding belum ada di Data Master: perintah impor akan membuatnya otomatis.
PETA_MAPEL = {
    'ppkn': 'Pendidikan Pancasila',
    'pendidikan agama': 'Pendidikan Agama Islam',
    'b.indo': 'Bahasa Indonesia',
    'mtk': 'Matematika',
    'ipas': 'IPAS',
    'seni': 'Seni Rupa',
    'pjok': 'PJOK',
    'b.inggris': 'Bahasa Inggris',
    'mulok': 'Muatan Lokal',
    'koding': 'Koding',
}


def _angka(nilai, catatan, konteks):
    """Ubah isi sel jadi Decimal 0-100. Kosong -> None. Tidak valid -> dicatat, hasilnya None."""
    if nilai is None or str(nilai).strip() == '':
        return None
    try:
        hasil = Decimal(str(nilai).strip().replace(',', '.'))
    except InvalidOperation:
        catatan.append(f'{konteks}: isi "{nilai}" bukan angka, dilewati')
        return None
    if not (0 <= hasil <= 100):
        catatan.append(f'{konteks}: angka {hasil} di luar 0-100, dilewati')
        return None
    return hasil.quantize(Decimal('0.01'))


def baca_nilai(path):
    """Baca satu file semester. Hasil: {'mapel': [...], 'dilewati': [...], 'catatan': [...]}
    mapel = [{'nama': nama di SIMONA, 'kolom_st': [(bab, label)], 'baris': [{'no','nama','st':[...], 'asts','asas'}]}]"""
    wb = openpyxl.load_workbook(path, data_only=True)
    hasil = {'mapel': [], 'dilewati': [], 'catatan': []}
    for ws in wb.worksheets:
        kunci = ws.title.strip().lower()
        if kunci not in PETA_MAPEL:
            hasil['dilewati'].append(ws.title)
            continue
        baris_semua = list(ws.iter_rows(values_only=True))
        judul = [str(c).strip().lower() if c is not None else '' for c in baris_semua[0]]
        try:
            i_asts, i_asas, i_no = judul.index('asts'), judul.index('asas'), judul.index('no')
            i_rapor = judul.index('rapor') if 'rapor' in judul else None
        except ValueError:
            raise ValueError(f'{path.name} / {ws.title}: kolom ASTS, ASAS, atau No tidak ditemukan')
        # kolom ST = semua kolom di antara NAMA dan ASTS (kalau ada)
        label_tp = [str(c).strip() if c is not None else '' for c in baris_semua[1]]
        kolom_st = [(urut, label_tp[i] or f'ST {urut}', i) for urut, i in enumerate(range(1, i_asts), start=1)]
        data = []
        for r in baris_semua[2:]:
            nama = (str(r[0]).strip() if r[0] is not None else '')
            no = (str(r[i_no]).strip() if r[i_no] is not None else '')
            if not nama or not no:
                continue
            konteks = f'{ws.title} / {nama}'
            data.append({
                'no': no, 'nama': nama,
                'st': [_angka(r[i], hasil['catatan'], konteks + f' ({lbl})') for _, lbl, i in kolom_st],
                'asts': _angka(r[i_asts], hasil['catatan'], konteks + ' (ASTS)'),
                'asas': _angka(r[i_asas], hasil['catatan'], konteks + ' (ASAS)'),
                # Rapor April: dipakai HANYA untuk mengisi ST bila file tidak punya kolom ST
                'rapor': _angka(r[i_rapor], hasil['catatan'], konteks + ' (Rapor)') if i_rapor is not None else None,
            })
        hasil['mapel'].append({'nama': PETA_MAPEL[kunci], 'kolom_st': [(u, l) for u, l, _ in kolom_st], 'baris': data})
    return hasil
