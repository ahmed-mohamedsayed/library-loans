"""Library lending: copies, loans, renewals and fines.

Two rules do most of the work and both live close to the database:

* a copy can only be on one open loan at a time - enforced by a partial unique
  index, not by a check in a view that a second request can race past;
* a loan is due 14 days after it was taken, may be renewed twice, and costs
  two units of currency per day once it is late, capped at thirty.
"""
from datetime import timedelta
from decimal import Decimal

from django.db import models
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

LOAN_DAYS = 14
MAX_RENEWALS = 2
FINE_PER_DAY = Decimal("2.00")
FINE_CAP = Decimal("30.00")


class Book(models.Model):
    title = models.CharField(max_length=200)
    author = models.CharField(max_length=120)
    isbn = models.CharField(max_length=20, blank=True)

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title

    def copies_total(self):
        return self.copies.count()

    def _free_copies(self):
        """Copies with no open loan.

        Exists(), not exclude(loans__returned_at__isnull=True): filtering a
        reverse foreign key with isnull joins with a LEFT JOIN, which treats a
        copy that has never been lent as "no open loan" and then exclude() drops
        it. An explicit EXISTS subquery says exactly what we mean.
        """
        open_loan = Loan.objects.filter(copy=OuterRef("pk"), returned_at__isnull=True)
        return self.copies.annotate(is_out=Exists(open_loan)).filter(is_out=False)

    def copies_available(self):
        return self._free_copies().count()

    def available_copy(self):
        return self._free_copies().first()


class Copy(models.Model):
    book = models.ForeignKey(Book, related_name="copies", on_delete=models.CASCADE)
    code = models.CharField(max_length=20, unique=True)

    class Meta:
        ordering = ["code"]
        verbose_name_plural = "copies"

    def __str__(self):
        return self.code

    def open_loan(self):
        return self.loans.filter(returned_at__isnull=True).first()


class Member(models.Model):
    name = models.CharField(max_length=120)
    email = models.EmailField(blank=True)
    joined_at = models.DateField(default=timezone.localdate)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def open_loans(self):
        return self.loans.filter(returned_at__isnull=True).select_related("copy__book")

    def total_fine(self, as_of=None):
        return sum((loan.fine(as_of) for loan in self.open_loans()), Decimal("0.00"))


class Loan(models.Model):
    copy = models.ForeignKey(Copy, related_name="loans", on_delete=models.CASCADE)
    member = models.ForeignKey(Member, related_name="loans", on_delete=models.CASCADE)
    borrowed_at = models.DateField(default=timezone.localdate)
    due_at = models.DateField()
    returned_at = models.DateField(null=True, blank=True)
    renewals = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["due_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["copy"],
                condition=Q(returned_at__isnull=True),
                name="one_open_loan_per_copy",
            )
        ]

    def __str__(self):
        return f"{self.copy.code} -> {self.member.name}"

    @classmethod
    def lend(cls, copy, member, borrowed_at=None):
        """Create a loan for a copy that is not already out."""
        borrowed_at = borrowed_at or timezone.localdate()
        if copy.loans.filter(returned_at__isnull=True).exists():
            raise ValueError(f"{copy.code} is already on loan")
        return cls.objects.create(
            copy=copy,
            member=member,
            borrowed_at=borrowed_at,
            due_at=borrowed_at + timedelta(days=LOAN_DAYS),
        )

    def days_overdue(self, as_of=None):
        as_of = as_of or timezone.localdate()
        return max(0, (as_of - self.due_at).days)

    def fine(self, as_of=None):
        if self.returned_at is not None:
            return Decimal("0.00")
        days = self.days_overdue(as_of)
        if days <= 0:
            return Decimal("0.00")
        return min(FINE_PER_DAY * days, FINE_CAP)

    def is_overdue(self, as_of=None):
        return self.returned_at is None and self.days_overdue(as_of) > 0

    def can_renew(self):
        return self.returned_at is None and self.renewals < MAX_RENEWALS and not self.is_overdue()

    def renew(self):
        if not self.can_renew():
            raise ValueError("this loan cannot be renewed")
        self.renewals += 1
        self.due_at = self.due_at + timedelta(days=LOAN_DAYS)
        self.save(update_fields=["renewals", "due_at"])
        return self

    def give_back(self, returned_at=None):
        self.returned_at = returned_at or timezone.localdate()
        self.save(update_fields=["returned_at"])
        return self
