from django.db.models import Count, F, IntegerField, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import LendForm
from .models import Book, Copy, Loan, Member


def _is_htmx(request):
    return request.headers.get("HX-Request") == "true"


def _annotated(queryset):
    """Total copies, copies currently out, and the difference as `available`.

    Both counts are subqueries rather than joins: counting through
    `copies__loans` would multiply the rows and counting with an isnull filter
    would quietly count copies that were never lent as "out".
    """
    total = (
        Copy.objects.filter(book=OuterRef("pk"))
        .values("book")
        .annotate(n=Count("id"))
        .values("n")
    )
    busy = (
        Loan.objects.filter(copy__book=OuterRef("pk"), returned_at__isnull=True)
        .values("copy__book")
        .annotate(n=Count("id"))
        .values("n")
    )
    return queryset.annotate(
        total=Coalesce(Subquery(total, output_field=IntegerField()), 0),
        busy=Coalesce(Subquery(busy, output_field=IntegerField()), 0),
    ).annotate(available=F("total") - F("busy"))


def _books(query=""):
    books = _annotated(Book.objects.all())
    if query:
        books = books.filter(Q(title__icontains=query) | Q(author__icontains=query))
    return books


def _book(pk):
    return get_object_or_404(_annotated(Book.objects.all()), pk=pk)


def book_list(request):
    query = request.GET.get("q", "").strip()
    context = {
        "books": _books(query),
        "query": query,
        "members": Member.objects.all(),
        "lend_form": LendForm(),
    }
    template = "library/_book_table.html" if _is_htmx(request) else "library/book_list.html"
    return render(request, template, context)


@require_POST
def lend(request, pk):
    book = _book(pk)
    form = LendForm(request.POST)
    error = None
    if form.is_valid():
        copy = book.available_copy()
        if copy is None:
            error = "No copy of this book is available."
        else:
            try:
                Loan.lend(copy, form.cleaned_data["member"])
            except ValueError as problem:
                error = str(problem)
    else:
        error = "Pick a member."
    book = _book(pk)
    return render(
        request,
        "library/_book_row.html",
        {"book": book, "members": Member.objects.all(), "error": error},
    )


def loans(request):
    open_loans = Loan.objects.filter(returned_at__isnull=True).select_related("copy__book", "member")
    context = {
        "loans": open_loans,
        "today": timezone.localdate(),
        "overdue_count": sum(1 for loan in open_loans if loan.is_overdue()),
    }
    template = "library/_loan_table.html" if _is_htmx(request) else "library/loans.html"
    return render(request, template, context)


@require_POST
def give_back(request, pk):
    loan = get_object_or_404(Loan, pk=pk)
    loan.give_back()
    return render(request, "library/_loan_row.html", {"loan": loan, "today": timezone.localdate()})


@require_POST
def renew(request, pk):
    loan = get_object_or_404(Loan, pk=pk)
    error = None
    try:
        loan.renew()
    except ValueError as problem:
        error = str(problem)
    return render(
        request,
        "library/_loan_row.html",
        {"loan": loan, "today": timezone.localdate(), "error": error},
    )


def members(request):
    rows = [
        {"member": member, "open": member.open_loans().count(), "fine": member.total_fine()}
        for member in Member.objects.all()
    ]
    return render(request, "library/members.html", {"rows": rows})


def member_detail(request, pk):
    member = get_object_or_404(Member, pk=pk)
    return render(
        request,
        "library/member_detail.html",
        {
            "member": member,
            "loans": member.loans.select_related("copy__book").order_by("-borrowed_at"),
            "fine": member.total_fine(),
            "today": timezone.localdate(),
        },
    )
