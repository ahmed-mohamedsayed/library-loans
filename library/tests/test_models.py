from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from library.models import MAX_RENEWALS, Book, Copy, Loan, Member

pytestmark = pytest.mark.django_db

TODAY = date(2026, 12, 14)


@pytest.fixture
def book():
    book = Book.objects.create(title="Clean Code", author="Robert Martin")
    Copy.objects.create(book=book, code="CC-1")
    Copy.objects.create(book=book, code="CC-2")
    return book


@pytest.fixture
def member():
    return Member.objects.create(name="Sara", email="sara@example.com")


def test_lend_sets_a_fourteen_day_due_date(book, member):
    copy = book.copies.first()
    loan = Loan.lend(copy, member, borrowed_at=TODAY)
    assert loan.borrowed_at == TODAY
    assert loan.due_at == TODAY + timedelta(days=14)
    assert loan.renewals == 0


def test_the_same_copy_cannot_be_lent_twice(book, member):
    copy = book.copies.first()
    Loan.lend(copy, member, borrowed_at=TODAY)
    with pytest.raises(ValueError):
        Loan.lend(copy, member, borrowed_at=TODAY)


def test_the_database_refuses_two_open_loans_for_one_copy(book, member):
    copy = book.copies.first()
    Loan.objects.create(copy=copy, member=member, borrowed_at=TODAY, due_at=TODAY)
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            Loan.objects.create(copy=copy, member=member, borrowed_at=TODAY, due_at=TODAY)


def test_a_returned_copy_can_be_lent_again(book, member):
    copy = book.copies.first()
    first = Loan.lend(copy, member, borrowed_at=TODAY)
    first.give_back(returned_at=TODAY + timedelta(days=3))
    second = Loan.lend(copy, member, borrowed_at=TODAY + timedelta(days=4))
    assert second.pk != first.pk


def test_no_fine_while_the_loan_is_on_time(book, member):
    loan = Loan.lend(book.copies.first(), member, borrowed_at=TODAY)
    assert loan.fine(as_of=TODAY + timedelta(days=13)) == Decimal("0.00")
    assert loan.is_overdue(as_of=TODAY + timedelta(days=13)) is False


def test_fine_grows_by_two_per_day(book, member):
    loan = Loan.lend(book.copies.first(), member, borrowed_at=TODAY)
    due = TODAY + timedelta(days=14)
    assert loan.fine(as_of=due) == Decimal("0.00")
    assert loan.fine(as_of=due + timedelta(days=1)) == Decimal("2.00")
    assert loan.fine(as_of=due + timedelta(days=5)) == Decimal("10.00")
    assert loan.days_overdue(as_of=due + timedelta(days=5)) == 5


def test_fine_is_capped(book, member):
    loan = Loan.lend(book.copies.first(), member, borrowed_at=TODAY)
    assert loan.fine(as_of=TODAY + timedelta(days=60)) == Decimal("30.00")


def test_returned_loans_have_no_fine(book, member):
    loan = Loan.lend(book.copies.first(), member, borrowed_at=TODAY)
    loan.give_back(returned_at=TODAY + timedelta(days=30))
    assert loan.fine(as_of=TODAY + timedelta(days=60)) == Decimal("0.00")


def test_renewing_extends_by_fourteen_days(book, member):
    loan = Loan.lend(book.copies.first(), member, borrowed_at=TODAY)
    original_due = loan.due_at
    loan.renew()
    assert loan.due_at == original_due + timedelta(days=14)
    assert loan.renewals == 1


def test_renewals_are_limited(book, member):
    loan = Loan.lend(book.copies.first(), member, borrowed_at=TODAY)
    for _ in range(MAX_RENEWALS):
        loan.renew()
    assert loan.can_renew() is False
    with pytest.raises(ValueError):
        loan.renew()


def test_an_overdue_loan_cannot_be_renewed(book, member):
    loan = Loan.lend(book.copies.first(), member, borrowed_at=TODAY - timedelta(days=30))
    assert loan.is_overdue(as_of=TODAY) is True
    with pytest.raises(ValueError):
        loan.renew()


def test_availability_follows_the_open_loans(book, member):
    assert book.copies_available() == 2
    Loan.lend(book.copies.first(), member, borrowed_at=TODAY)
    assert book.copies_available() == 1
    assert book.available_copy().code == "CC-2"


def test_member_total_fine_adds_up_the_open_loans(book, member):
    other = Book.objects.create(title="Refactoring", author="Martin Fowler")
    Copy.objects.create(book=other, code="RF-1")
    Loan.lend(book.copies.first(), member, borrowed_at=TODAY - timedelta(days=30))
    Loan.lend(other.copies.first(), member, borrowed_at=TODAY)
    assert member.total_fine(as_of=TODAY) == Decimal("30.00")
