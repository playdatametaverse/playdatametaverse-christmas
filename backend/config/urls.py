from django.urls import include, path
from learning.views import learning_page

from campus_control.views import freeze

from christmas import arcade, closing, rankings

urlpatterns = [
    path('api/christmas/rankings/', rankings.rankings),
    path('api/christmas/arcade/start/', arcade.start),
    path('api/christmas/arcade/<uuid:pk>/measure/', arcade.measure),
    path('api/christmas/arcade/<uuid:pk>/finish/', arcade.finish),
    path('api/christmas/arcade/<uuid:pk>/abort/', arcade.abort),
    path('accounts/event-exit/', closing.exit_page, name='event-exit'),
    path('api/christmas/results/', closing.results),
    path('api/christmas/results/<uuid:pk>/ack/', closing.acknowledge),
    path("api/christmas/wish-tree/", include("wish_tree.urls")),
    path("api/campus/freeze/", freeze, name="campus-freeze"),
    path("api/messages/", include("direct_messages.urls")),
    path("api/ads/", include("ad_bridge.game.urls")),
    path("api/accounts/", include("accounts.urls", namespace="accounts-api")),
    path("api/points/", include("points.urls")),
    path("api/christmas/market/", include("gift_market.urls")),
    path("api/learning/", include("learning.urls")),
    path("learning/", learning_page, name="learning-home"),
    path("accounts/", include("accounts.urls")),
    path("api/community/", include("community.urls")),
    path("", include("eventing.urls")),
    path("", include("campus.urls")),
]
