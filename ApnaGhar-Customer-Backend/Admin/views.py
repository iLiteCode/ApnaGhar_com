# views.py
from django.shortcuts import render

def admin_panel(request):
    return render(request, "Admin_frontend/index.html")
