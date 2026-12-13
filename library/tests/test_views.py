from datetime import date, timedelta

import pytest
from django.urls import reverse

from library.models import Book, Copy, Loan, Member

pytestmark = pytest.mark.django_db

TODAY = date(2026, 12, 14)


@pytest.fixture
def library():
    book = Book.objects.create(title="Clean Code", author="Robert Martin")
    Copy.objects.create(book=book, code="CC-1")
    member = Member.objects.create(name="Sara", email="sara@example.com")
    return book, member


def test_book_list_shows_availability(client, library):
    response = client.get(reverse("book-list"))
    assert response.status_code == 200
    assert b"Clean Code" in response.content
    assert b"1 of 1" in response.content


def test_search_returns_a_fragment(client, library):
    response = client.get(reverse("book-list"), {"q": "clean"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert b"Clean Code" in response.content
    assert b"<html" not in response.content

    response = client.get(reverse("book-list"), {"q": "nothing"}, HTTP_HX_REQUEST="true")
    assert b"No books match" in response.content


def test_lending_through_htmx_returns_the_row(client, library):
    book, member = library
    response = client.post(
        reverse("lend", args=[book.pk]), {"member": member.pk}, HTTP_HX_REQUEST="true"
    )
    assert response.status_code == 200
    assert b"all out" in response.content
    assert Loan.objects.count() == 1


def test_lending_an_unavailable_book_reports_the_problem(client, library):
    book, member = library
    Loan.lend(book.copies.first(), member, borrowed_at=TODAY)
    response = client.post(
        reverse("lend", args=[book.pk]), {"member": member.pk}, HTTP_HX_REQUEST="true"
    )
    assert response.status_code == 200
    assert b"No copy of this book is available" in response.content
    assert Loan.objects.count() == 1


def test_open_loans_page_marks_overdue_loans(client, library):
    book, member = library
    Loan.lend(book.copies.first(), member, borrowed_at=TODAY - timedelta(days=20))
    response = client.get(reverse("loan-list"))
    assert response.status_code == 200
    assert b"days late" in response.content


def test_returning_a_loan_through_htmx(client, library):
    book, member = library
    loan = Loan.lend(book.copies.first(), member, borrowed_at=TODAY)
    response = client.post(reverse("loan-return", args=[loan.pk]), HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    loan.refresh_from_db()
    assert loan.returned_at is not None
    assert book.copies_available() == 1


def test_renewing_a_loan_through_htmx(client, library):
    book, member = library
    loan = Loan.lend(book.copies.first(), member, borrowed_at=TODAY)
    due_before = loan.due_at
    response = client.post(reverse("loan-renew", args=[loan.pk]), HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    loan.refresh_from_db()
    assert loan.due_at == due_before + timedelta(days=14)
    assert loan.renewals == 1


def test_members_page_lists_fines(client, library):
    book, member = library
    Loan.lend(book.copies.first(), member, borrowed_at=TODAY - timedelta(days=30))
    response = client.get(reverse("member-list"))
    assert response.status_code == 200
    assert b"Sara" in response.content
    assert b"30.00" in response.content
