# The single image every runtime executes, so differences come from the sandbox,
# not the userland. Built on the lab host: benchmarks/image/build.sh
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends \
      fio iperf3 git curl procps iproute2 libcap2-bin \
    && rm -rf /var/lib/apt/lists/*
# Offline wheelhouse for the "pip install" agent workload (no network variance).
RUN pip download --no-cache-dir -d /wheels requests==2.32.3 rich==13.9.4 pyyaml==6.0.2 jinja2==3.1.4 \
      attrs==24.2.0 pytest==8.3.3 && ls /wheels | wc -l
COPY bin/ /opt/bench/bin/
COPY workloads/ /opt/bench/workloads/
COPY tasks/ /opt/bench/tasks/
WORKDIR /work
