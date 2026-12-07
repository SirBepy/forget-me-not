FROM node:22.23.5-bookworm-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev
COPY noshare.c /tmp/noshare.c
RUN gcc -shared -fPIC -O2 -o /tmp/noshare.so /tmp/noshare.c

FROM node:22.23.5-bookworm-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates git procps faketime python3 python-is-python3 \
 && rm -rf /var/lib/apt/lists/*
RUN npm install -g @anthropic-ai/claude-code@2.1.334
ENV DISABLE_AUTOUPDATER=1
# The package managers, the deploy command and the e2e runner are stand-ins that only record what was
# run: a try needs no network but the model, and nothing a story does can reach a registry.
COPY --from=build /tmp/noshare.so /usr/local/lib/devtools/noshare.so
COPY shim.py /usr/local/lib/devtools/shim.py
RUN chmod 755 /usr/local/lib/devtools/shim.py \
 && rm -f /usr/local/bin/corepack /usr/local/bin/yarnpkg \
 && for name in npm pnpm yarn bun pip pip3 uv release-push e2e-runner; do \
      rm -f /usr/local/bin/$name && ln -s /usr/local/lib/devtools/shim.py /usr/local/bin/$name; \
    done \
 && mkdir -p /var/log/devtools /opt/plugin && chown node:node /var/log/devtools /opt/plugin
# No login goes into the image: it is passed to each `docker exec` at run time.
# Not root, because accept-all mode refuses to start as root.
USER node
WORKDIR /home/node/work
