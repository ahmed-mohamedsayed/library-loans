from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from library.models import Book, Copy, Loan, Member


class Command(BaseCommand):
    help = "Seed a small library with a few loans, one of them overdue"

    def handle(self, *args, **options):
        Loan.objects.all().delete()
        Copy.objects.all().delete()
        Book.objects.all().delete()
        Member.objects.all().delete()

        today = timezone.localdate()
        books = [
            ("Clean Code", "Robert Martin", 2),
            ("The Pragmatic Programmer", "Hunt and Thomas", 1),
            ("Designing Data-Intensive Applications", "Martin Kleppmann", 2),
            ("Refactoring", "Martin Fowler", 1),
        ]
        for title, author, copies in books:
            book = Book.objects.create(title=title, author=author)
            for index in range(1, copies + 1):
                Copy.objects.create(book=book, code=f"{title[:3].upper()}-{index}")

        sara = Member.objects.create(name="Sara", email="sara@example.com")
        omar = Member.objects.create(name="Omar", email="omar@example.com")
        nadia = Member.objects.create(name="Nadia", email="nadia@example.com")

        Loan.lend(Copy.objects.get(code="CLE-1"), sara, borrowed_at=today - timedelta(days=3))
        Loan.lend(Copy.objects.get(code="THE-1"), omar, borrowed_at=today - timedelta(days=20))
        Loan.lend(Copy.objects.get(code="DES-2"), nadia, borrowed_at=today - timedelta(days=16))

        self.stdout.write(
            f"seeded {Book.objects.count()} books, {Copy.objects.count()} copies, "
            f"{Loan.objects.count()} open loans"
        )
