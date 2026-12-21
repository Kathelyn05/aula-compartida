from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/auth/', include('apps.users.api_urls')),
    path('', include('apps.core.urls')),
    path('', include('apps.users.urls')),
    path('academic/', include('apps.academic.urls')),
    path('', include('apps.resources.urls')),
    path('', include('apps.interactions.urls')),
    path('moderacion/', include('apps.moderation.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler403 = 'apps.core.views.error_403'

admin.site.site_header = 'AulaCompartida — Administración'
admin.site.site_title = 'AulaCompartida'
admin.site.index_title = 'Panel de administración'
