from django.urls import path, include
from rest_framework import routers
from rest_framework.authtoken.views import obtain_auth_token
from . import views

router = routers.DefaultRouter()
router.register('Post', views.PostViewSet)

urlpatterns = [
    path('', views.post_list, name='post_list'),
    path('post/<int:pk>/', views.post_detail, name='post_detail'),
    path('post/new/', views.post_new, name='post_new'),
    path('post/<int:pk>/edit/', views.post_edit, name='post_edit'),
    path('js_test/', views.js_test, name='js_test'),
    path('stats/', views.stats, name='stats'),
    path('api_root/', include(router.urls)),
    path('api_root/login/', obtain_auth_token, name='api_login'),
    path('api_root/me/', views.me, name='api_me'),
    path('api_root/theft_stats/', views.theft_stats, name='api_theft_stats'),
]
