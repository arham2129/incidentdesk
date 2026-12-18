from asgiref.sync import async_to_sync
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from channels.layers import get_channel_layer
from django.db import transaction


class Updates(AsyncJsonWebsocketConsumer):
    async def connect(self):
        if not self.scope["user"].is_authenticated:
            return await self.close(code=4401)
        self.group = "user." + str(self.scope["user"].pk)
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        if hasattr(self, "group"):
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def changed(self, event):
        await self.send_json({"refresh": True})


def notify(user_id):
    transaction.on_commit(
        lambda: async_to_sync(get_channel_layer().group_send)(
            "user." + str(user_id), {"type": "changed"}
        ),
        robust=True,
    )
