ARG PROXY=
ARG OC_VERSION=2.4.6
FROM docker.io/debian:trixie-slim
ARG PROXY
ARG OC_VERSION
ENV http_proxy=${PROXY} https_proxy=${PROXY} HTTP_PROXY=${PROXY} HTTPS_PROXY=${PROXY}
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates curl git bash xz-utils \
      openssh-client rsync jq unzip zip less procps nano \
      iputils-ping dnsutils \
      nodejs npm build-essential cmake \
 && rm -rf /var/lib/apt/lists/*
RUN curl -fsSL https://github.com/anomalyco/opencode/releases/download/v${OC_VERSION}/opencode-linux-x64.tar.gz \
    | tar xz -C /usr/local/bin && chmod +x /usr/local/bin/opencode
ARG MINICONDA_URL=https://repo.anaconda.com/miniconda/Miniconda3-latest-Linux-x86_64.sh
RUN curl -fsSL ${MINICONDA_URL} -o /tmp/m.sh \
 && bash /tmp/m.sh -b -p /opt/miniconda-seed && rm /tmp/m.sh
ARG CONDA_MIRROR=
RUN if [ -n "${CONDA_MIRROR}" ]; then printf 'channels: []\ndefault_channels:\n  - %s/pkgs/main\n  - %s/pkgs/r\ncustom_channels:\n  conda-forge: %s/cloud\nshow_channel_urls: true\n' \
     "${CONDA_MIRROR}" "${CONDA_MIRROR}" "${CONDA_MIRROR}" > /root/.condarc; fi
ARG PIP_INDEX=
RUN if [ -n "${PIP_INDEX}" ]; then mkdir -p /root/.config/pip \
 && printf '[global]\nindex-url = %s\n' "${PIP_INDEX}" > /root/.config/pip/pip.conf; fi
COPY entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh
ENV no_proxy=localhost,127.0.0.1 NO_PROXY=localhost,127.0.0.1
ENV http_proxy= https_proxy= HTTP_PROXY= HTTPS_PROXY=
ENV PATH=/opt/conda/bin:$PATH
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
CMD ["sleep", "infinity"]
