from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.urls import reverse


class MasukView(LoginView):
    template_name = 'akun/login.html'
    redirect_authenticated_user = True

    def get_success_url(self):
        if self.request.user.peran == 'admin':
            return reverse('dashboard_admin')
        return reverse('dashboard_guru')


@login_required
def dashboard_admin(request):
    if request.user.peran != 'admin':
        return redirect('dashboard_guru')
    return render(request, 'akun/dashboard_sementara.html', {'judul': 'Dashboard Admin'})


@login_required
def dashboard_guru(request):
    if request.user.peran != 'guru':
        return redirect('dashboard_admin')
    return render(request, 'akun/dashboard_sementara.html', {'judul': 'Dashboard Guru'})