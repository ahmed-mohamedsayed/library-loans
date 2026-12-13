from django.urls import path

from . import views

urlpatterns = [
    path("", views.book_list, name="book-list"),
    path("books/<int:pk>/lend/", views.lend, name="lend"),
    path("loans/", views.loans, name="loan-list"),
    path("loans/<int:pk>/return/", views.give_back, name="loan-return"),
    path("loans/<int:pk>/renew/", views.renew, name="loan-renew"),
    path("members/", views.members, name="member-list"),
    path("members/<int:pk>/", views.member_detail, name="member-detail"),
]
