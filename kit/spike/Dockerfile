FROM node:22.23.5-bookworm-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates git procps faketime \
 && rm -rf /var/lib/apt/lists/*
RUN npm install -g @anthropic-ai/claude-code@2.1.334
ENV DISABLE_AUTOUPDATER=1
# No login goes into the image: it is passed to each `docker exec` at run time.
# Not root, because accept-all mode refuses to start as root.
USER node
WORKDIR /home/node/work
