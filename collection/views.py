from django.contrib.auth.decorators import login_required
from django.shortcuts import render


@login_required
def my_collection(request):
    """My Collection. Entries arrive in Phase 2; for now the page is empty."""
    return render(request, "collection/index.html")
