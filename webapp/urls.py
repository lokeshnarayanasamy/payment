from django.urls import path
from webapp import views   # or from accounts import views

urlpatterns = [
    path('', views.login_page, name='login_page'),
    path('send-otp/', views.send_otp, name='send_otp'),
    path('verify-otp/', views.verify_otp, name='verify_otp'),
    path('select-account/', views.register_business_view, name='select_account'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('upload-logo/', views.upload_logo, name='upload_logo'),
    
    #categories
    path("categories/", views.category_list, name="category_list"),
    path("categories/create/", views.create_category, name="create_category"),
    path("categories/<slug:slug>/toggle-active/", views.toggle_category_active, name="toggle_category_active"),
    path("categories/<slug:slug>/update/", views.update_category, name="update_category"),
    path("categories/<slug:slug>/delete/", views.delete_category, name="delete_category"),

    #product
    path('product/', views.product_list, name='product_list'), 
    path('product/create/', views.product_create, name='product_create'),
    path('product/<slug:slug>/', views.product_view, name='product_view'),
    path('product/<slug:slug>/update/', views.product_update, name='product_update'),
    path('product/<slug:slug>/delete/', views.product_delete, name='product_delete'),

    #member

    path('members/create/', views.create_member, name='create_member'),
    path('members/', views.member_list, name='member_list'),

    #event
    path('event/',views.event_list,name='event'),

    #group
    path('group/', views.group_list, name='group_list'),
    path('group/create/', views.group_create, name='group_create'),
    path('group/update/<int:pk>/', views.group_update, name='group_update'),
    path('group/delete/<int:pk>/', views.group_delete, name='group_delete'),
    
    
]