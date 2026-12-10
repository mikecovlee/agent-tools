# agent-tools webui — single container: nginx reverse proxy + python panel API.
# Build context = agent-tools repo root.
# Pinned to match the auth-gateway gate nginx (reproducible builds).
FROM nginx:1.30-alpine

RUN apk add --no-cache python3 docker-cli docker-cli-compose

# management CLI + webui assets, self-contained in the image
COPY bin/agent-tools /opt/agent-tools/bin/agent-tools
COPY webui/ /opt/agent-tools/webui/
RUN chmod +x /opt/agent-tools/bin/agent-tools /opt/agent-tools/webui/entrypoint.sh

# runtime dir + docker socket are bind-mounted (see webui/docker-compose.yml.tmpl):
# the panel needs the sqlite registry, generated instances, and docker access.
ENV AGENT_TOOLS_BIN=/opt/agent-tools/bin/agent-tools \
    AGENT_TOOLS_RENDER=/opt/agent-tools/webui/render.py \
    AGENT_TOOLS_WEBUI_DIR=/webui \
    AGENT_TOOLS_WEBUI_BACKEND=8711 \
    AGENT_TOOLS_NGINX=nginx

EXPOSE 8000
ENTRYPOINT ["/opt/agent-tools/webui/entrypoint.sh"]
