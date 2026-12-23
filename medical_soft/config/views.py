# config/views.py
from django.shortcuts import render
from django.contrib.auth.decorators import login_required

def home(request):
    """
    Renders the home page.
    """
    if request.user.is_authenticated:
        return render(request, 'home.html')
    else:
        return render(request, 'home.html', {'show_auth_links': True})