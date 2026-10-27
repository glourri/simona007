from django.contrib.auth.views import LogoutView
from django.urls import path
from django.views.generic import RedirectView

from beranda import views as beranda_views   # <-- BARU: pinjam views dari app beranda, diberi nama "beranda_views"

from . import views

urlpatterns = [
    path('', RedirectView.as_view(pattern_name='login')),
    path('login/', views.MasukView.as_view(), name='login'),
    path('logout/', LogoutView.as_view(next_page='login'), name='logout'),
    path('dashboard/admin/', beranda_views.dashboard_admin, name='dashboard_admin'),   # <-- DIUBAH: views.dashboard_admin -> beranda_views.dashboard_admin
    path('dashboard/guru/', views.dashboard_guru, name='dashboard_guru'),
    path('profil/', views.profil, name='profil'),
    path('segera-hadir/<slug:fitur>/', views.segera_hadir, name='segera_hadir'),

]