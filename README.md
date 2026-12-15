# cs16-relay

WebSocket-to-UDP relay for browser Xash3D CS 1.6 clients.

Browsers and Telegram Mini Apps cannot open raw UDP sockets to game
servers, so the game engine sends packets over a WebSocket to this relay,
and the relay sends them as UDP to the chosen HLDS server (ports
27000-27999 only) and returns replies over the same WebSocket.

Protocol (binary WebSocket frames, stdlib-only Python):

- client -> relay: `0x01` + IPv4 (4 bytes) + UDP port (2 bytes, big-endian) + HLDS packet
- relay -> client: `0x02` + source IPv4 (4 bytes) + source port (2 bytes, big-endian) + packet

`GET /` returns `cs16-relay ok` (health check / wake-up probe).

## Deploy on Render (free)

The `render.yaml` Blueprint defines a free Python web service
(cs16-relay, Frankfurt, build `pip install -r requirements.txt`,
start `python app.py`, health check `/`).

Manual equivalent: New -> Web Service, Python, instance type Free,
build command `pip install -r requirements.txt`,
start command `python app.py`, region Frankfurt.

Free instances spin down after 15 minutes without inbound traffic and
spin back up (~1 minute) on the next HTTP request or WebSocket
connection. 750 free instance-hours/month per workspace.
