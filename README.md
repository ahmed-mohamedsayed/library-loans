# Library loans

A small lending desk: books with several physical copies, members, loans with a
due date, renewals, and fines for the ones that come back late. Django plus HTMX,
so lending, returning and renewing are one fragment swap each.

```
Lend     Clean Code / CC-1 -> Sara      due 2026-12-28 (14 days)
Renew    due moves to 2027-01-11        renewals 1 of 2
Late     20 days overdue                fine 30.00 (capped)
```

## The rules that need enforcing

**One open loan per copy.** A copy cannot be lent twice. This is enforced by a
partial unique index on `Loan(copy)` where `returned_at IS NULL`, not by a check
in the view: two librarians clicking at the same moment would both pass a view
check, and only the database can stop the second insert. `test_the_database_refuses_two_open_loans_for_one_copy`
proves the constraint is really there.

**Renewals.** Fourteen days, twice, and only while the loan is on time. A late
loan has to come back; it cannot be extended into a longer debt.

**Fines.** 2.00 per day late, capped at 30.00, zero once the copy is returned.
Fines are computed from the due date, never stored: there is no nightly job to
forget to run, and no stale number on a member's page.

**Availability.** `copies_available()` counts copies with no open loan using an
explicit `EXISTS` subquery. The obvious version - `copies.exclude(loans__returned_at__isnull=True)`
- is wrong: filtering a reverse foreign key with `isnull` joins with a LEFT JOIN,
so a copy that has never been lent matches the condition and gets excluded. The
list page has the same trap in annotation form, so both counts there are
subqueries too.

## Data model

```
Book     title, author, isbn
Copy     book, code                        (one row per physical copy)
Member   name, email, joined_at
Loan     copy, member, borrowed_at, due_at, returned_at, renewals
```

## Screens

| Page | What it does |
| --- | --- |
| `/` | Books with availability and an inline "lend to" form; search is debounced and swaps the table |
| `/loans/` | Open loans with late days and fines, renew and return buttons per row |
| `/members/` | Members with open-loan counts and outstanding fines |
| `/members/<id>/` | One member's loan history |

## Running it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

The seed creates four books, six copies, three members and three open loans, one
of them well past its due date so the late styling and the fine are visible.

## Tests

```bash
pytest
```

21 tests:

- loans: a 14-day due date, the same copy refused twice by the helper and by the
  database, a returned copy lendable again;
- fines: nothing while on time, 2.00 per late day, capped at 30.00, nothing once
  returned, and a member's total across two loans;
- renewals: extends by 14 days, stops after two, refused once overdue;
- availability: counts follow the open loans, and the free copy is the right one;
- the views: book list with availability, search returning a fragment, lending
  over HTMX, lending an unavailable book reporting the problem, the overdue
  marker, returning and renewing over HTMX, and the members page showing fines.

## Layout

```
config/                 settings, urls
library/models.py       Book, Copy, Member, Loan; the lending rules
library/views.py        books, loans, members; HTMX endpoints
library/templates/      base, book table and row, loan table and row, members
library/tests/          model and view tests
```

## What I would do next

- Reservations: a queue per book, so a returned copy goes to the next person
  instead of the next click.
- Fines as ledger entries, so a waived fine is a row with a reason instead of a
  number that quietly disappears.
- A barcode field and a scanner-first lend screen.

## بالعربي

مكتبة صغيرة بـ Django وHTMX: كتب ونسخ، أعضاء، استعارات، تجديد، وغرامات.

أهم قاعدة إن النسخة الواحدة متبقاش مستعارة مرتين، وده متعمول بقيد في قاعدة البيانات نفسه (unique index على الاستعارات المفتوحة)، مش بشرط في الـ view لأن اتنين ممكن يضغطوا في نفس اللحظة ويعدّوا الشرط. الغرامة 2 في اليوم وبحد أقصى 30، وبتتحسب من تاريخ الاستحقاق ومش متخزنة، فمفيش رقم قديم على صفحة العضو.

فيه كمان فخ في حساب المتاح: `exclude(loans__returned_at__isnull=True)` بيعمل LEFT JOIN فبيستبعد النسخ اللي عمرها ما اتسلفت، عشان كده المتاح بيتحسب بـ `EXISTS`.

التشغيل:

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

الاختبارات بـ `pytest` (21 اختبار).
