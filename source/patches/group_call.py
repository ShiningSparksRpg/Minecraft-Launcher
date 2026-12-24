"""A group call shares the desktop account lock and cancellation policy with direct calls."""
import asyncio

from direct_call import DirectCall, finish_media
from native_services import check


class GroupCall(DirectCall):
    count = 0
    public_room = False

    async def _exchange(self, invite):
        from group_audio import GroupHeadset, RoomHeadset
        from voice_media import AudioPeer

        async def request(method, *args):
            return await asyncio.wait_for(asyncio.to_thread(self._request, method, *args), 10)

        snapshot = (await request(self.voice.accept_group, invite) if invite is not None
                    else await request(self.voice.start, self.room))
        if self.cancelled():
            return
        ice = snapshot["ice"]
        self.notify("members" if self.public_room else ("connecting" if invite else "ringing"))
        audio = self.audio = RoomHeadset() if self.public_room else GroupHeadset()
        if self.public_room:
            audio.mute_requested = self.muted
        versions = {}
        links, receivers, deadlines = {}, {}, {}
        closing = {}
        playback = None
        clock = asyncio.get_running_loop().time
        ring_deadline = clock() + 50

        async def drop(uid):
            task = receivers.pop(uid, None)
            if task:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            deadlines.pop(uid, None)
            closing.pop(uid, None)
            audio.source.remove(uid)
            await finish_media(links.pop(uid).close())

        async def negotiate(uid, update):
            pair = [p for p in update["peers"] if p in (uid, self.account.id)]
            return await links[uid].negotiate(dict(update, peers=pair))

        try:
            while not self.cancelled() and isinstance(snapshot, dict):
                members = [uid for uid in snapshot["peers"] if uid != self.account.id]
                check(len(members) <= 5)
                latest = {m[0]: m[3] for m in self.voice.members} if self.public_room else {}
                for uid in list(links):
                    if uid not in members or latest.get(uid) != versions.get(uid):
                        await drop(uid)
                versions = latest
                if self.public_room:
                    audio.update_members(self.voice.members)
                    self.notify("members")
                    if playback and not members:
                        audio.set_input(False)
                if not members:
                    if not self.public_room and (playback or clock() > ring_deadline):
                        return
                else:
                    if not playback:
                        audio.source.mute(self.muted.is_set())
                        if self.cancelled():
                            return
                        audio.start()
                        playback = asyncio.create_task(audio.playback())
                        self.notify("connecting")
                    if self.public_room:
                        self.microphone(audio)
                    if not audio.stream.active or playback.done():
                        raise ConnectionError
                    for uid in members:
                        if uid not in links:
                            links[uid] = AudioPeer(ice, audio.source.add(uid))
                            deadlines[uid] = clock() + 40
                    # Build offers concurrently so the server heartbeat stays within its lease.
                    pending = [uid for uid in members if uid not in closing and
                               links[uid].pc.connectionState not in ("closed", "failed")]
                    results = await asyncio.wait_for(asyncio.gather(
                        *(negotiate(uid, snapshot) for uid in pending), return_exceptions=True), 12)
                    for result in results:
                        if isinstance(result, BaseException):
                            raise result
                        if result:
                            await request(self.voice.signal, *result)
                    connected = 0
                    for uid, peer in links.items():
                        if uid not in receivers and not peer.received.empty():
                            receivers[uid] = asyncio.create_task(audio.receive(uid, peer.received.get_nowait()))
                        receiver = receivers.get(uid)
                        if (receiver and receiver.done()) or peer.pc.connectionState in ("closed", "failed"):
                            # WebRTC teardown may arrive before the signalling leave.
                            # Only the next server snapshot can confirm membership.
                            if clock() > closing.setdefault(uid, clock() + 4):
                                raise ConnectionError
                            continue
                        if peer.pc.connectionState == "connected" and receiver:
                            connected += 1
                        elif clock() > deadlines[uid]:
                            raise ConnectionError
                    if connected and self.count != connected + 1:
                        self.count = connected + 1
                        self.notify("connected")
                await asyncio.sleep(0.5 if closing else 1.5 if self.count else 0.8)
                snapshot = await request(self.voice.poll)
        finally:
            self.audio = None
            try:
                audio.close()
            finally:
                tasks = list(receivers.values()) + ([playback] if playback else [])
                for task in tasks:
                    task.cancel()
                await finish_media(asyncio.gather(*tasks, *(p.close() for p in links.values()),
                                                  return_exceptions=True))
