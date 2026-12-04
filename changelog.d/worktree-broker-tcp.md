- **The worktree broker has a TCP mode, which the hook reaches through srt's proxy.** On Linux,
  srt's seccomp filter refuses a new Unix socket inside the box, so the worktree hook could not
  reach the broker's socket under `agentbox` (K228). `worktree.py --listen <base> --parent <pid>
  --settings <file>` binds `127.0.0.1` at a port that the system picks, makes a token of 32 random
  bytes, and writes `<base>-box.json`, the srt settings with `127.0.0.1:<port>` added to
  `network.allowedDomains`, and `<base>.addr`, the line `127.0.0.1:<port> <token>`, both with mode
  600. It answers only a request whose `broker_token` is its token. Where `AGENTBOX_BROKER` is
  `127.0.0.1:<port>`, the hook opens a `CONNECT` tunnel through the proxy of `HTTP_PROXY`, else
  `http_proxy`, with the URL's credential, and sends the token of `AGENTBOX_BROKER_TOKEN`; a proxy
  that refuses the tunnel fails the hook with a line that quotes its status. The socket route
  stays, and `agentbox` does not start the TCP mode yet.
