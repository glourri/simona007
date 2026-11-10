# =====================================================================
# 🆕 BARU (Kajol) - Tag template {% lonceng %}
# Dipasang di base_admin.html & base_guru.html. Tag ini:
#   1. mengambil daftar notifikasi pengguna yang sedang login (absensi/notifikasi.py)
#   2. menggambar tombol lonceng + panelnya (templates/absensi/_lonceng.html)
# =====================================================================
from django import template

from absensi.notifikasi import notifikasi_untuk

register = template.Library()


@register.inclusion_tag('absensi/_lonceng.html', takes_context=True)
def lonceng(context):
    request = context.get('request')
    pengguna = getattr(request, 'user', None)
    if pengguna is None or not pengguna.is_authenticated:
        return {'daftar': [], 'id_pengguna': 0}
    return {
        'daftar': notifikasi_untuk(pengguna),
        'id_pengguna': pengguna.pk,
    }